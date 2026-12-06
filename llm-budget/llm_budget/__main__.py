import argparse
import json
import sys
from decimal import Decimal

from .budget import Budget, BudgetError, status_json


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="llm_budget")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--db", required=True)
    common.add_argument("--caps", required=True, help="scope=usd,scope=usd")
    common.add_argument("--cycle-start-day", type=int, default=1)
    common.add_argument("--tz", default="America/Sao_Paulo")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status", parents=[common], help="print cycle status per scope as JSON")
    st = sub.add_parser(
        "settle-stale",
        parents=[common],
        help="settle open reservations older than a limit at their reserved maximum",
    )
    st.add_argument("--scope", required=True)
    st.add_argument("--older-than-s", type=float, required=True)
    st.add_argument("--as-max", action="store_true", help="required: charge the reserved max")
    args = p.parse_args(argv)

    if args.cmd == "settle-stale" and not args.as_max:
        print(
            "settle-stale needs explicit --as-max (reservations are charged at max)",
            file=sys.stderr,
        )
        return 2
    caps = {k: Decimal(v) for k, v in (kv.split("=", 1) for kv in args.caps.split(","))}
    budget = Budget(args.db, caps, cycle_start_day=args.cycle_start_day, tz=args.tz)
    try:
        if args.cmd == "status":
            out = {scope: json.loads(status_json(budget.status(scope))) for scope in caps}
        else:
            out = {"settled": budget.settle_stale(args.scope, args.older_than_s)}
    except BudgetError as exc:
        print(f"budget unavailable: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(out, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
