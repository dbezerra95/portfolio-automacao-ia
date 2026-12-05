import os
import sqlite3
import subprocess
import sys
import threading
import time
from datetime import datetime
from decimal import Decimal as D
from zoneinfo import ZoneInfo

import pytest

from llm_budget import (
    AlreadySettled,
    Budget,
    BudgetExceeded,
    BudgetUnavailable,
    Price,
    command_hook,
    cost_from_usage,
    max_cost,
)
from llm_budget.__main__ import main

SP = ZoneInfo("America/Sao_Paulo")


class Clock:
    def __init__(self, *args):
        self.now = datetime(*args, tzinfo=SP)

    def __call__(self):
        return self.now


@pytest.fixture
def db(tmp_path):
    return tmp_path / "vol" / "budget.db"


def make(db, **kw):
    kw.setdefault("caps", {"a": D(10), "b": D(5)})
    return Budget(db, **kw)


def test_reserve_settle_lower_and_higher(db):
    b = make(db)
    r1 = b.reserve("a", "4")
    assert b.status("a")["reserved"] == D(4)
    b.settle(r1, D("1.5"))
    r2 = b.reserve("a", "2")
    b.settle(r2, D("3.25"))  # real cost above reservation is recorded as is
    st = b.status("a")
    assert (st["spent"], st["reserved"], st["remaining"], st["cap"]) == (
        D("4.75"),
        D(0),
        D("5.25"),
        D(10),
    )
    assert b.status("b")["spent"] == 0


def test_db_created_with_0600_and_dirs(db):
    make(db).reserve("a", 1)
    assert db.exists()
    assert (db.stat().st_mode & 0o777) == 0o600


def test_exactly_at_cap_passes_and_over_cap_records_nothing(db):
    b = make(db)
    b.reserve("a", 10)
    with pytest.raises(BudgetExceeded):
        b.reserve("a", "0.000001")
    assert b.status("a")["reserved"] == D(10)
    con = sqlite3.connect(db)
    assert con.execute("SELECT COUNT(*) FROM spend").fetchone()[0] == 1


def test_open_reservation_keeps_counting(db):
    b = make(db)
    b.reserve("b", 5)
    with pytest.raises(BudgetExceeded):
        make(db).reserve("b", "0.01")


@pytest.mark.parametrize("bad", ["-1", "NaN", "Infinity", 1.5, "abc"])
def test_invalid_amount_is_unavailable(db, bad):
    with pytest.raises(BudgetUnavailable):
        make(db).reserve("a", bad)


def test_unknown_scope_is_unavailable(db):
    with pytest.raises(BudgetUnavailable):
        make(db).reserve("nope", 1)


def test_double_settle_and_settle_after_release(db):
    b = make(db)
    r = b.reserve("a", 1)
    b.settle(r, "0.5")
    with pytest.raises(AlreadySettled):
        b.settle(r, "0.5")
    r2 = b.reserve("a", 1)
    b.release(r2)
    assert b.status("a")["reserved"] == 0
    with pytest.raises(AlreadySettled):
        b.settle(r2, 1)


def test_guard_exception_settles_at_max_and_propagates(db):
    b = make(db)
    with pytest.raises(RuntimeError), b.guard("a", 3):
        raise RuntimeError("boom")
    st = b.status("a")
    assert (st["spent"], st["reserved"]) == (D(3), D(0))


def test_guard_respects_settle_inside_block_and_release(db):
    b = make(db)
    with b.guard("a", 3) as r:
        b.settle(r, 1)
    with pytest.raises(RuntimeError), b.guard("a", 3) as r:
        b.release(r)
        raise RuntimeError("not sent")
    st = b.status("a")
    assert (st["spent"], st["reserved"]) == (D(1), D(0))


def test_guard_over_cap_raises_before_block(db):
    b = make(db)
    ran = False
    with pytest.raises(BudgetExceeded), b.guard("b", 6):
        ran = True
    assert not ran


def test_threads_never_exceed_cap(db):
    b = make(db, caps={"a": D(10)})
    ok = []

    def work():
        try:
            ok.append(b.reserve("a", "0.7"))
        except BudgetExceeded:
            pass

    ts = [threading.Thread(target=work) for _ in range(40)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(ok) == 14  # floor(10 / 0.7)
    assert b.status("a")["reserved"] == D("9.8")


CHILD = """
import sys
from decimal import Decimal
from llm_budget import Budget, BudgetExceeded
b = Budget(sys.argv[1], {"a": Decimal(10)}, busy_timeout_s=30)
n = 0
for _ in range(15):
    try:
        b.reserve("a", "0.7")
        n += 1
    except BudgetExceeded:
        pass
print(n)
"""


def test_processes_never_exceed_cap(db):
    make(db, caps={"a": D(10)}).reserve("a", 0)  # create schema first
    procs = [
        subprocess.Popen([sys.executable, "-c", CHILD, str(db)], stdout=subprocess.PIPE, text=True)
        for _ in range(3)
    ]
    total = sum(int(p.communicate()[0]) for p in procs)
    assert all(p.returncode == 0 for p in procs)
    assert total == 14
    assert make(db, caps={"a": D(10)}).status("a")["reserved"] == D("9.8")


def test_corrupt_file_is_unavailable(db):
    db.parent.mkdir(parents=True)
    db.write_bytes(b"this is not a sqlite database" * 100)
    with pytest.raises(BudgetUnavailable):
        make(db).reserve("a", 1)


@pytest.mark.skipif(os.geteuid() == 0, reason="root ignores directory permissions")
def test_inaccessible_dir_is_unavailable(tmp_path):
    d = tmp_path / "locked"
    d.mkdir()
    d.chmod(0)
    try:
        with pytest.raises(BudgetUnavailable):
            make(d / "sub" / "b.db").reserve("a", 1)
    finally:
        d.chmod(0o700)


def test_locked_by_other_transaction_is_unavailable(db):
    b = make(db, busy_timeout_s=0.2)
    b.reserve("a", 1)
    holder = sqlite3.connect(db, isolation_level=None)
    holder.execute("BEGIN IMMEDIATE")
    try:
        with pytest.raises(BudgetUnavailable):
            b.reserve("a", 1)
    finally:
        holder.execute("ROLLBACK")
        holder.close()
    b.reserve("a", 1)


def test_cycle_rollover_day_7(db):
    clock = Clock(2026, 12, 6, 23, 59, 59)
    b = make(db, cycle_start_day=7, clock=clock)
    b.settle(b.reserve("a", 10), 10)
    assert b.status("a")["cycle_id"] == "2026-11-07"
    with pytest.raises(BudgetExceeded):
        b.reserve("a", 1)
    clock.now = datetime(2026, 12, 7, 0, 0, 0, tzinfo=SP)
    assert b.status("a")["cycle_id"] == "2026-12-07"
    assert b.status("a")["spent"] == 0
    b.reserve("a", 10)


def test_cycle_year_boundary(db):
    b = make(db, cycle_start_day=7, clock=Clock(2027, 1, 6, 12, 0))
    assert b.status("a")["cycle_id"] == "2026-12-07"


def test_cycle_uses_timezone_not_utc(db):
    # 02:00 UTC on Dec 7 is still Dec 6 in Sao Paulo
    clock = lambda: datetime(2026, 12, 7, 2, 0, tzinfo=ZoneInfo("UTC"))
    assert make(db, cycle_start_day=7, clock=clock).status("a")["cycle_id"] == "2026-11-07"


@pytest.mark.parametrize(
    ("now", "expected"),
    [
        ((2026, 2, 27, 12, 0), "2026-01-31"),  # Feb has 28 days: anchor is Feb 28
        ((2026, 2, 28, 0, 0), "2026-02-28"),
        ((2026, 3, 30, 12, 0), "2026-02-28"),  # Mar 31 not reached yet
        ((2026, 3, 31, 0, 0), "2026-03-31"),
        ((2026, 4, 29, 12, 0), "2026-03-31"),
        ((2026, 4, 30, 0, 0), "2026-04-30"),  # Apr has 30 days: anchor is Apr 30
        ((2028, 2, 29, 0, 0), "2028-02-29"),  # leap year
    ],
)
def test_cycle_day_31_uses_last_day_of_short_months(db, now, expected):
    b = make(db, cycle_start_day=31, clock=Clock(*now))
    assert b.status("a")["cycle_id"] == expected


def test_alerts_fire_once_survive_reopen_and_return_next_cycle(db):
    calls = []
    clock = Clock(2026, 12, 10, 12, 0)

    def mk():
        return make(db, alert_hook=lambda *a: calls.append(a), clock=clock, stale_after_s=10**9)

    b = mk()
    r = b.reserve("a", 4)
    assert calls == []
    b.settle(r, 5)  # exactly 50%
    assert [c[1] for c in calls] == [0.5]
    b.reserve("a", 3)  # 80%
    assert [c[1] for c in calls] == [0.5, 0.8]
    assert calls[1][0:2] == ("a", 0.8) and calls[1][2:4] == (D(8), D(10))
    b2 = mk()
    b2.reserve("a", 1)
    assert len(calls) == 2
    clock.now = datetime(2027, 1, 2, tzinfo=SP)
    b2.reserve("a", 9)
    assert [c[1] for c in calls[2:]] == [0.5, 0.8]
    assert calls[2][4] == "2027-01-01"


def test_both_thresholds_crossed_at_once(db):
    calls = []
    make(db, alert_hook=lambda *a: calls.append(a[1])).reserve("a", 9)
    assert calls == [0.5, 0.8]


def test_failing_hook_does_not_block_and_is_retried(db):
    calls = []
    state = {"fail": True}

    def hook(*a):
        calls.append(a[1])
        if state["fail"]:
            raise RuntimeError("discord down")

    b = make(db, alert_hook=hook, thresholds=(0.5,))
    r = b.reserve("a", 6)  # must not raise
    assert b.status("a")["reserved"] == D(6)  # status retries too, still failing
    state["fail"] = False
    b.settle(r, 6)  # retry happens here
    b.reserve("a", 1)
    assert calls == [0.5, 0.5, 0.5]


def test_command_hook_runs_without_shell_and_message_last(tmp_path):
    out = tmp_path / "out.txt"
    script = tmp_path / "h.sh"
    script.write_text(f'#!/bin/sh\nprintf "%s|%s" "$1" "$2" > {out}\n')
    script.chmod(0o755)
    command_hook([str(script), "tag"])("a", 0.8, D(8), D(10), "2026-12-01")
    tag, msg = out.read_text().split("|", 1)
    assert tag == "tag" and "a" in msg and "80%" in msg and "US$ 8 of 10" in msg


def test_command_hook_failure_raises(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        command_hook(["false"])("a", 0.5, D(5), D(10), "c")


def test_cost_from_usage_exact():
    price = Price(D(3), D(15), D("3.75"), D("0.30"))
    usage = {
        "input_tokens": 1000,
        "output_tokens": 500,
        "cache_creation_input_tokens": 2000,
        "cache_read_input_tokens": 10000,
    }
    # 0.003 + 0.0075 + 0.0075 + 0.003
    assert cost_from_usage(usage, price) == D("0.021")
    assert cost_from_usage({}, price) == 0
    assert cost_from_usage({"input_tokens": 1}, price) == D("0.000003")


def test_max_cost_uses_dearer_input_rate():
    price = Price(D(3), D(15), D("3.75"), D("0.30"))
    assert max_cost(price, 1000, 500) == D("0.01125")  # 0.00375 + 0.0075
    assert max_cost(Price(D(3), D(15)), 1000, 500) == D("0.0105")


def test_cli_status(db, capsys):
    assert main(["status", "--db", str(db), "--caps", "demo-rag=10,demo-lead=2.5"]) == 0
    import json

    out = json.loads(capsys.readouterr().out)
    assert out["demo-rag"]["cap"] == "10" and out["demo-lead"]["remaining"] == "2.5"


def test_high_precision_amount_rounds_up_not_half_even(db):
    b = make(db)
    r = b.reserve("a", D("1.0000000000000000000000000001"))
    b.settle(r, D("1.0000000000000000000000000001"))
    assert b.status("a")["spent"] == D("1.000001")


def test_absurd_settle_is_unavailable_and_keeps_reservation(db):
    b = make(db)
    r = b.reserve("a", D(1))
    with pytest.raises(BudgetUnavailable):
        b.settle(r, D(10) ** 20)
    assert b.status("a")["reserved"] == D(1)


def _stale_budget(db, clock, calls=None, **kw):
    hook = (lambda *a: calls.append(a)) if calls is not None else None
    return make(db, clock=clock, alert_hook=hook, thresholds=(), stale_after_s=1800, **kw)


def test_status_open_count_and_oldest_age(db):
    clock = Clock(2026, 12, 10, 12, 0)
    b = _stale_budget(db, clock)
    st = b.status("a")
    assert st["open_count"] == 0 and st["oldest_open_age_s"] is None
    b.reserve("a", 1)
    clock.now = datetime(2026, 12, 10, 12, 5, tzinfo=SP)
    b.reserve("a", 1)
    clock.now = datetime(2026, 12, 10, 12, 6, tzinfo=SP)
    st = b.status("a")
    assert st["open_count"] == 2 and st["oldest_open_age_s"] == 360
    assert st["reserved"] == D(2)  # a stuck reservation keeps counting


def test_stale_alert_once_per_reservation_across_reopen(db):
    clock = Clock(2026, 12, 10, 12, 0)
    calls = []
    b = _stale_budget(db, clock, calls)
    b.reserve("a", 1)
    clock.now = datetime(2026, 12, 10, 12, 30, tzinfo=SP)  # exactly 1800 s: not yet stale
    b.status("a")
    assert calls == []
    clock.now = datetime(2026, 12, 10, 12, 30, 1, tzinfo=SP)
    b.status("a")
    b.status("a")
    _stale_budget(db, clock, calls).status("a")
    assert [(c[0], c[1], c[2], c[3]) for c in calls] == [("a", "stale", D(1), D(10))]
    b.reserve("a", 1)  # second, fresh reservation: no new alert yet
    assert len(calls) == 1
    clock.now = datetime(2026, 12, 10, 13, 5, tzinfo=SP)
    b.status("a")
    assert len(calls) == 2


def test_stale_alert_failing_hook_does_not_block_and_is_retried(db):
    clock = Clock(2026, 12, 10, 12, 0)
    state = {"fail": True, "n": 0}

    def hook(*a):
        state["n"] += 1
        if state["fail"]:
            raise RuntimeError("down")

    b = make(db, clock=clock, alert_hook=hook, thresholds=(), stale_after_s=60)
    b.reserve("a", 1)
    clock.now = datetime(2026, 12, 10, 12, 2, tzinfo=SP)
    assert b.status("a")["open_count"] == 1  # does not raise
    state["fail"] = False
    b.status("a")
    b.status("a")
    assert state["n"] == 2


def test_command_hook_stale_message(tmp_path):
    out = tmp_path / "o.txt"
    script = tmp_path / "h.sh"
    script.write_text(f'#!/bin/sh\nprintf "%s" "$1" > {out}\n')
    script.chmod(0o755)
    command_hook([str(script)])("a", "stale", D(1), D(10), "2026-12-01")
    assert "stale" in out.read_text()


def test_settle_stale_charges_max_and_spares_new(db):
    clock = Clock(2026, 12, 10, 12, 0)
    b = _stale_budget(db, clock)
    b.reserve("a", 3)  # crashed caller
    clock.now = datetime(2026, 12, 10, 14, 0, tzinfo=SP)
    b.reserve("a", 2)  # fresh
    assert b.settle_stale("a", 3600) == 1
    st = b.status("a")
    assert (st["spent"], st["reserved"], st["open_count"]) == (D(3), D(2), 1)
    assert b.settle_stale("a", 3600) == 0
    with pytest.raises(BudgetUnavailable):
        b.settle_stale("nope", 1)
    with pytest.raises(BudgetUnavailable):
        b.settle_stale("a", -1)


def test_cli_settle_stale_requires_as_max(db, capsys):
    b = make(db)  # real clock, as the CLI uses
    b.reserve("a", 3)
    args = [
        "settle-stale",
        "--db",
        str(db),
        "--caps",
        "a=10",
        "--scope",
        "a",
        "--older-than-s",
        "0",
    ]
    time.sleep(0.05)
    assert main(args) == 2
    assert b.status("a")["open_count"] == 1
    capsys.readouterr()
    assert main([*args, "--as-max"]) == 0
    import json

    assert json.loads(capsys.readouterr().out) == {"settled": 1}
    assert b.status("a")["spent"] == D(3)


def test_cli_status_has_open_fields(db, capsys):
    assert main(["status", "--db", str(db), "--caps", "a=10"]) == 0
    import json

    out = json.loads(capsys.readouterr().out)["a"]
    assert out["open_count"] == 0 and out["oldest_open_age_s"] is None
