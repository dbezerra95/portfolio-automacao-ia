# LLM Budget

**English** | [Português](README.pt-BR.md)
> Per-cycle spending cap in US$ for LLM calls. If the control fails, the call does not go out.

Small, standard-library-only module (SQLite). Wired into [rag-normativos](../rag-normativos/README.md) and [lead-qualifier-agent](../lead-qualifier-agent/README.md) through `Meter`.

## The rule
`reserve()` either returns a `Reservation` or raises. **If it did not return a `Reservation`, the LLM call must not be made.** That covers `BudgetExceeded` (cap would be crossed) and `BudgetUnavailable` (DB unreachable, locked past the timeout, corrupt, disk full, scope without a cap, negative or non-finite amount). Fail closed.

## How it works
- Caps are US$ per scope (`{"demo-rag": 10, "demo-rpa": 5}`). A scope without a cap is an error.
- Monthly cycle anchored on `cycle_start_day` in the given timezone (day 7: 07/12 00:00 to 06/01 23:59:59). A new cycle starts from zero. If the day does not exist in a month (31 in April, 30/31 in February), the cycle starts on that month's last day.
- `reserve` runs in `BEGIN IMMEDIATE`: settled spend + open reservations + requested max must be <= cap (exactly at the cap passes).
- Open reservations never expire and count at their maximum until `settle` or `release`.
- Money is `Decimal`; stored as integer micro-dollars. Costs and reservations round up to the next micro-dollar, caps round down. Floats are rejected.
- Alerts (default 50% and 80% of committed = spent + reserved) fire once per scope, cycle and threshold, persisted in SQLite. A failing hook never fails the operation; the alert is retried on the next one.

## Usage (pseudocode)
```python
from decimal import Decimal
from llm_budget import Budget, BudgetError, Price, command_hook, cost_from_usage, max_cost

budget = Budget(
    "/data/llm-budget/budget.db",
    caps={"demo-rag": Decimal(10), "demo-rpa": Decimal(5)},
    cycle_start_day=7,
    alert_hook=command_hook(["/opt/scripts/discord_alert.sh", "#alerts"]),
)
price = Price(
    input=Decimal("3"),
    output=Decimal("15"),
    cache_write=Decimal("3.75"),
    cache_read=Decimal("0.30"),
)  # you supply prices

try:
    with budget.guard("demo-rag", max_cost(price, 8000, 1000)) as r:
        response = call_llm(prompt, max_tokens=1000)  # your SDK call
        budget.settle(r, cost_from_usage(response.usage, price))
except BudgetError:
    return "demo temporarily unavailable"  # the call never happened
```
Exception inside the block without `settle`/`release`: the reservation is settled at its maximum and the exception propagates. Call `release(r)` only when the request provably was not sent.

## Meter (OpenAI-compatible apps)
`meter_from_env(scope, default_cap_usd, default_max_output_tokens)` builds a `Meter` from the environment and never raises; a bad configuration makes every `call` raise `BudgetUnavailable`. `meter.call(send, *prompt_texts)` reserves the worst case (prompt UTF-8 bytes + 64 tokens as the input bound, the configured `max_tokens` as output), runs `send(max_tokens)` and settles the `usage` reported in the response (`prompt_tokens`, `completion_tokens`); without usable usage, or if `send` raises, the call is charged at the reserved maximum.

| Variable | Default | Meaning |
| --- | --- | --- |
| `LLM_BUDGET_DB` | `.llm-budget/budget.db` | SQLite file (persistent volume in Docker) |
| `LLM_BUDGET_USD` | per app | Cap per cycle for the app's scope |
| `LLM_BUDGET_CYCLE_DAY` | `1` | Cycle start day |
| `LLM_BUDGET_TZ` | `America/Sao_Paulo` | Cycle timezone |
| `LLM_BUDGET_ALERT_CMD` | empty (log line) | Command for 50%/80%/stale alerts; message appended as last argument |
| `LLM_PRICE_INPUT_PER_MTOK` / `LLM_PRICE_OUTPUT_PER_MTOK` | none (required) | US$ per million tokens; missing price = no call |
| `LLM_MAX_OUTPUT_TOKENS` | per app | Sent as `max_tokens` and used in the reservation |

## CLI
```
python -m llm_budget status --db /data/llm-budget/budget.db --caps demo-rag=10,demo-rpa=5
```

## Where to mount the volume
The DB path is a parameter; directory and schema are created on first use (file mode 0600, WAL). Put it on a persistent volume (for example a Docker volume mounted at `/data/llm-budget`). All processes of all demos that share a budget must point to the same file on the same host (SQLite locking does not work over network filesystems). Losing the file resets the spend, so back it up with the rest of the volume.

## Stuck reservations
If a process dies after `reserve`, its reservation stays open and keeps counting at its maximum, so the cap shrinks silently; it is never released as zero. `status()` (and the CLI) report `open_count` and `oldest_open_age_s` (null when none). A reservation open longer than `stale_after_s` (default 1800) triggers `alert_hook(scope, "stale", committed, cap, cycle_id)` once per reservation (persisted, retried if the hook fails; checked on reserve, settle and status; `command_hook` words it accordingly). After checking that the call really died, charge those reservations at their maximum with `budget.settle_stale(scope, older_than_s)` or `python -m llm_budget settle-stale --db PATH --caps a=10 --scope a --older-than-s 3600 --as-max` (`--as-max` is mandatory).

## Tests
`uv run pytest -q`
