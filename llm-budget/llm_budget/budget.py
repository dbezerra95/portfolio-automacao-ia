import calendar
import json
import logging
import os
import sqlite3
import subprocess
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, date, datetime
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from pathlib import Path
from zoneinfo import ZoneInfo

log = logging.getLogger("llm_budget")

MICRO = 1_000_000
STALE = "stale"  # alert_hook threshold value for a reservation open too long

SCHEMA = """
CREATE TABLE IF NOT EXISTS spend (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scope TEXT NOT NULL,
    cycle_id TEXT NOT NULL,
    state TEXT NOT NULL CHECK (state IN ('open', 'settled', 'released')),
    max_micro INTEGER NOT NULL,
    actual_micro INTEGER,
    label TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS spend_scope_cycle ON spend (scope, cycle_id);
CREATE TABLE IF NOT EXISTS alerts (
    scope TEXT NOT NULL,
    cycle_id TEXT NOT NULL,
    threshold TEXT NOT NULL,
    fired INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (scope, cycle_id, threshold)
);
"""


class BudgetError(Exception):
    pass


class BudgetExceeded(BudgetError):
    """The reservation would push the scope over its cap. Nothing was recorded."""


class BudgetUnavailable(BudgetError):
    """The control itself failed. If reserve raised, the LLM call must not go out."""


class AlreadySettled(BudgetError):
    pass


@dataclass(frozen=True)
class Reservation:
    id: int
    scope: str
    cycle_id: str
    max_cost_usd: Decimal


def _to_micro(value, rounding) -> int:
    if isinstance(value, (float, bool)):
        raise TypeError("money must be Decimal, int or str, never float")
    d = Decimal(value)
    if not d.is_finite() or d < 0:
        raise ValueError(f"invalid amount: {value!r}")
    with localcontext() as ctx:
        ctx.prec = 80
        return int((d * MICRO).to_integral_value(rounding))


def _from_micro(micro: int) -> Decimal:
    return Decimal(micro) / MICRO


def _cycle_start(local_date: date, day: int) -> date:
    """Start date of the cycle containing local_date. A day missing in a month
    (31 in April, 30/31 in February) falls back to that month's last day."""

    def anchor(y: int, m: int) -> date:
        return date(y, m, min(day, calendar.monthrange(y, m)[1]))

    start = anchor(local_date.year, local_date.month)
    if local_date >= start:
        return start
    y, m = (
        (local_date.year - 1, 12)
        if local_date.month == 1
        else (local_date.year, local_date.month - 1)
    )
    return anchor(y, m)


def command_hook(argv: list[str], timeout: float = 10.0) -> Callable:
    """Alert hook that runs an external command with the message as last argument."""

    def hook(scope, threshold, committed, cap, cycle_id):
        if threshold == STALE:
            msg = (
                f"LLM budget {scope}: reservation open past stale limit, counted at its max "
                f"(US$ {committed} of {cap}, cycle {cycle_id})"
            )
        else:
            pct = int(Decimal(str(threshold)) * 100)
            msg = (
                f"LLM budget {scope}: {pct}% of cap reached "
                f"(US$ {committed} of {cap}, cycle {cycle_id})"
            )
        subprocess.run([*argv, msg], timeout=timeout, check=True, capture_output=True)

    return hook


class Budget:
    def __init__(
        self,
        db_path,
        caps: dict,
        cycle_start_day: int = 1,
        tz: str = "America/Sao_Paulo",
        alert_hook: Callable | None = None,
        thresholds=(0.5, 0.8),
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        busy_timeout_s: float = 5.0,
        stale_after_s: float = 1800,
    ):
        if not 1 <= cycle_start_day <= 31:
            raise ValueError("cycle_start_day must be between 1 and 31")
        self.db_path = Path(db_path)
        self._caps = {s: _to_micro(c, ROUND_FLOOR) for s, c in caps.items()}
        self.cycle_start_day = cycle_start_day
        self._tz = ZoneInfo(tz)
        self._hook = alert_hook
        self._thresholds = {str(Decimal(str(t))): Decimal(str(t)) for t in thresholds}
        self._raw_thresholds = {str(Decimal(str(t))): t for t in thresholds}
        self._clock = clock
        self._busy_ms = int(busy_timeout_s * 1000)
        self._stale_after_s = stale_after_s

    # -- infrastructure ---------------------------------------------------

    def _cycle_id(self) -> str:
        now = self._clock()
        if now.tzinfo is None:
            raise ValueError("clock must return an aware datetime")
        return _cycle_start(now.astimezone(self._tz).date(), self.cycle_start_day).isoformat()

    def _cap(self, scope: str) -> int:
        if scope not in self._caps:
            raise BudgetUnavailable(f"scope without cap: {scope!r}")
        return self._caps[scope]

    def _connect(self) -> sqlite3.Connection:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        os.close(os.open(self.db_path, os.O_RDWR | os.O_CREAT, 0o600))
        conn = sqlite3.connect(self.db_path, timeout=self._busy_ms / 1000, isolation_level=None)
        conn.execute(f"PRAGMA busy_timeout = {self._busy_ms}")
        self._enable_wal(conn)
        return conn

    def _enable_wal(self, conn: sqlite3.Connection) -> None:
        # Switching journal mode ignores busy_timeout when processes race on a brand-new
        # file, so retry within the same time budget. Once WAL is set it is persistent.
        deadline = time.monotonic() + self._busy_ms / 1000
        while conn.execute("PRAGMA journal_mode").fetchone()[0] != "wal":
            try:
                conn.execute("PRAGMA journal_mode = WAL")
            except sqlite3.OperationalError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.01)

    @contextmanager
    def _txn(self) -> Iterator[sqlite3.Connection]:
        """BEGIN IMMEDIATE transaction; infrastructure failures become BudgetUnavailable."""
        conn = None
        try:
            conn = self._connect()
            conn.execute("BEGIN IMMEDIATE")
            for stmt in SCHEMA.strip().split(";"):
                if stmt.strip():
                    conn.execute(stmt)
            try:
                yield conn
            except BaseException:
                conn.execute("ROLLBACK")
                raise
            conn.execute("COMMIT")
        except BudgetError:
            raise
        except (sqlite3.Error, OSError, OverflowError) as exc:
            raise BudgetUnavailable(f"budget store failed: {exc}") from exc
        finally:
            if conn is not None:
                conn.close()

    def _sums(self, conn, scope: str, cycle_id: str) -> tuple[int, int]:
        spent, reserved = conn.execute(
            "SELECT"
            " COALESCE(SUM(CASE WHEN state = 'settled' THEN actual_micro END), 0),"
            " COALESCE(SUM(CASE WHEN state = 'open' THEN max_micro END), 0)"
            " FROM spend WHERE scope = ? AND cycle_id = ?",
            (scope, cycle_id),
        ).fetchone()
        return spent, reserved

    def _queue_alerts(self, conn, scope: str, cycle_id: str) -> None:
        cap = self._caps[scope]
        spent, reserved = self._sums(conn, scope, cycle_id)
        committed = spent + reserved
        for key, th in self._thresholds.items():
            if Decimal(committed) >= th * cap:
                conn.execute(
                    "INSERT OR IGNORE INTO alerts (scope, cycle_id, threshold) VALUES (?, ?, ?)",
                    (scope, cycle_id, key),
                )

    def _open_rows(self, conn, scope: str) -> list[tuple[int, str, int, float]]:
        """Open reservations of the scope (any cycle) as (id, cycle_id, max_micro, age_s)."""
        now = self._clock()
        return [
            (i, c, m, (now - datetime.fromisoformat(t)).total_seconds())
            for i, c, m, t in conn.execute(
                "SELECT id, cycle_id, max_micro, created_at FROM spend"
                " WHERE scope = ? AND state = 'open'",
                (scope,),
            )
        ]

    def _queue_stale(self, conn, scope: str) -> None:
        for rid, cycle_id, _, age in self._open_rows(conn, scope):
            if age > self._stale_after_s:
                conn.execute(
                    "INSERT OR IGNORE INTO alerts (scope, cycle_id, threshold) VALUES (?, ?, ?)",
                    (scope, cycle_id, f"{STALE}:{rid}"),
                )

    def _deliver_alerts(self, scope: str) -> None:
        if self._hook is None:
            return
        try:
            with self._txn() as conn:
                pending = conn.execute(
                    "SELECT cycle_id, threshold FROM alerts WHERE scope = ? AND fired = 0",
                    (scope,),
                ).fetchall()
                committed_by_cycle = {
                    c: sum(self._sums(conn, scope, c)) for c in {c for c, _ in pending}
                }
                # claim before calling the hook so concurrent processes fire once
                conn.executemany(
                    "UPDATE alerts SET fired = 1"
                    " WHERE scope = ? AND cycle_id = ? AND threshold = ?",
                    [(scope, c, k) for c, k in pending],
                )
        except BudgetError:
            log.exception("could not read pending alerts")
            return
        cap = _from_micro(self._caps[scope])
        pending.sort(key=lambda p: (p[1].startswith(f"{STALE}:"), p[0], p[1]))
        for cycle_id, key in pending:
            committed = _from_micro(committed_by_cycle[cycle_id])
            threshold = STALE if key.startswith(f"{STALE}:") else self._raw_thresholds[key]
            try:
                self._hook(scope, threshold, committed, cap, cycle_id)
            except Exception:
                log.exception("alert hook failed; will retry on next operation")
                try:
                    with self._txn() as conn:
                        conn.execute(
                            "UPDATE alerts SET fired = 0"
                            " WHERE scope = ? AND cycle_id = ? AND threshold = ?",
                            (scope, cycle_id, key),
                        )
                except BudgetError:
                    log.exception("could not mark alert as pending")

    # -- public API ---------------------------------------------------------

    def reserve(self, scope: str, max_cost_usd, label: str = "") -> Reservation:
        try:
            cap = self._cap(scope)
            max_micro = _to_micro(max_cost_usd, ROUND_CEILING)
            cycle_id = self._cycle_id()
        except (ValueError, ArithmeticError, TypeError) as exc:
            raise BudgetUnavailable(str(exc)) from exc
        with self._txn() as conn:
            spent, reserved = self._sums(conn, scope, cycle_id)
            if spent + reserved + max_micro > cap:
                raise BudgetExceeded(
                    f"{scope}: {_from_micro(spent + reserved)} committed + "
                    f"{_from_micro(max_micro)} requested > cap {_from_micro(cap)}"
                )
            cur = conn.execute(
                "INSERT INTO spend (scope, cycle_id, state, max_micro, label, created_at)"
                " VALUES (?, ?, 'open', ?, ?, ?)",
                (scope, cycle_id, max_micro, label, self._clock().isoformat()),
            )
            self._queue_alerts(conn, scope, cycle_id)
            self._queue_stale(conn, scope)
            rid = cur.lastrowid
        self._deliver_alerts(scope)
        return Reservation(rid, scope, cycle_id, _from_micro(max_micro))

    def _close(self, r: Reservation, state: str, actual_micro: int | None) -> None:
        with self._txn() as conn:
            cur = conn.execute(
                "UPDATE spend SET state = ?, actual_micro = ? WHERE id = ? AND state = 'open'",
                (state, actual_micro, r.id),
            )
            if cur.rowcount == 0:
                row = conn.execute("SELECT state FROM spend WHERE id = ?", (r.id,)).fetchone()
                if row is None:
                    raise BudgetError(f"unknown reservation {r.id}")
                raise AlreadySettled(f"reservation {r.id} is already {row[0]}")
            self._queue_alerts(conn, r.scope, r.cycle_id)
            self._queue_stale(conn, r.scope)
        self._deliver_alerts(r.scope)

    def settle(self, reservation: Reservation, actual_cost_usd) -> None:
        """Record the real cost, which may be below or above the reserved maximum."""
        try:
            micro = _to_micro(actual_cost_usd, ROUND_CEILING)
        except (ValueError, ArithmeticError, TypeError) as exc:
            raise BudgetUnavailable(str(exc)) from exc
        self._close(reservation, "settled", micro)

    def release(self, reservation: Reservation) -> None:
        """Only when the call provably was not sent."""
        self._close(reservation, "released", None)

    @contextmanager
    def guard(self, scope: str, max_cost_usd, label: str = "") -> Iterator[Reservation]:
        r = self.reserve(scope, max_cost_usd, label)
        try:
            yield r
        except BaseException:
            try:
                self.settle(r, r.max_cost_usd)
            except AlreadySettled:
                pass
            except BudgetError:
                log.exception("could not settle reservation %s at max; it stays open", r.id)
            raise

    def status(self, scope: str) -> dict:
        try:
            cap = self._cap(scope)
            cycle_id = self._cycle_id()
        except ValueError as exc:
            raise BudgetUnavailable(str(exc)) from exc
        with self._txn() as conn:
            spent, reserved = self._sums(conn, scope, cycle_id)
            open_rows = self._open_rows(conn, scope)
            self._queue_stale(conn, scope)
        self._deliver_alerts(scope)
        return {
            "scope": scope,
            "cycle_id": cycle_id,
            "cap": _from_micro(cap),
            "spent": _from_micro(spent),
            "reserved": _from_micro(reserved),
            "remaining": _from_micro(cap - spent - reserved),
            "open_count": len(open_rows),
            "oldest_open_age_s": max((r[3] for r in open_rows), default=None),
        }

    def settle_stale(self, scope: str, older_than_s: float) -> int:
        """Settle open reservations older than the limit at their reserved maximum.

        For reservations whose caller crashed after reserve. Never releases as zero.
        Returns how many were settled.
        """
        try:
            self._cap(scope)  # validates scope
            cycle_id = self._cycle_id()
            if isinstance(older_than_s, bool) or not older_than_s >= 0:
                raise ValueError(f"invalid older_than_s: {older_than_s!r}")
        except (ValueError, TypeError) as exc:
            raise BudgetUnavailable(str(exc)) from exc
        with self._txn() as conn:
            ids = [(r[0],) for r in self._open_rows(conn, scope) if r[3] > older_than_s]
            conn.executemany(
                "UPDATE spend SET state = 'settled', actual_micro = max_micro WHERE id = ?", ids
            )
            self._queue_alerts(conn, scope, cycle_id)
            self._queue_stale(conn, scope)
        self._deliver_alerts(scope)
        return len(ids)


def status_json(status: dict) -> str:
    return json.dumps({k: str(v) if isinstance(v, Decimal) else v for k, v in status.items()})
