"""Wrap OpenAI-compatible HTTP calls in reserve/settle, configured from the environment.

The app supplies `send(max_output_tokens) -> dict` (the parsed JSON body). `Meter.call`
reserves the worst case before `send` runs and settles the cost reported in `usage`.
If the meter is misconfigured or the budget refuses, `send` is never called.
"""

import logging
import os
import shlex
from collections.abc import Callable, Mapping
from datetime import datetime
from decimal import Decimal, InvalidOperation

from .budget import Budget, BudgetUnavailable, command_hook
from .cost import Price, cost_from_usage, max_cost

log = logging.getLogger("llm_budget")

# Allowance for chat-template and special tokens on top of the byte bound.
PROMPT_OVERHEAD_TOKENS = 64
DEFAULT_DB = ".llm-budget/budget.db"


def input_token_bound(*texts: str) -> int:
    """Upper bound for prompt tokens.

    Byte-level BPE tokenizers emit at least one UTF-8 byte per token, so the byte count
    bounds the token count; a fixed allowance covers role markers and special tokens.
    """
    return sum(len(t.encode("utf-8")) for t in texts) + PROMPT_OVERHEAD_TOKENS


def _count(value) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


def openai_usage(usage) -> dict | None:
    """Map OpenAI-style usage to cost_from_usage keys; None when it is missing or malformed."""
    if not isinstance(usage, Mapping):
        return None
    prompt = _count(usage.get("prompt_tokens"))
    completion = _count(usage.get("completion_tokens", 0))
    if prompt is None or completion is None:
        return None
    return {"input_tokens": prompt, "output_tokens": completion}


def log_hook(scope, threshold, committed, cap, cycle_id) -> None:
    """Default alert hook: a log line (no user content, only amounts)."""
    log.warning(
        "LLM budget %s: alert %s (US$ %s of %s, cycle %s)",
        scope,
        threshold,
        committed,
        cap,
        cycle_id,
    )


class Meter:
    def __init__(
        self,
        budget: Budget | None,
        scope: str,
        price: Price | None,
        max_output_tokens: int,
        error: str | None = None,
    ):
        self.budget = budget
        self.scope = scope
        self.price = price
        self.max_output_tokens = max_output_tokens
        self.error = error

    def call(self, send: Callable[[int], dict], *prompt_texts: str, label: str = "") -> dict:
        """Reserve the worst case, run `send`, settle the reported cost.

        Raises BudgetExceeded / BudgetUnavailable before `send` when the call must not go out.
        Without a usable `usage` in the response the call is charged at the reserved maximum.
        An exception from `send` charges the maximum too (the request may have been billed).
        """
        if self.error is not None or self.budget is None or self.price is None:
            raise BudgetUnavailable(self.error or "LLM budget is not configured")
        worst = max_cost(self.price, input_token_bound(*prompt_texts), self.max_output_tokens)
        with self.budget.guard(self.scope, worst, label) as reservation:
            body = send(self.max_output_tokens)
            usage = openai_usage(body.get("usage") if isinstance(body, Mapping) else None)
            cost = cost_from_usage(usage, self.price) if usage else reservation.max_cost_usd
            self.budget.settle(reservation, cost)
        return body


def _money(env: Mapping[str, str], name: str, default: str | None = None) -> Decimal:
    raw = env.get(name, "").strip() or default
    if raw is None:
        raise ValueError(f"{name} is not set; refusing to call the LLM without it")
    try:
        value = Decimal(raw)
    except InvalidOperation as exc:
        raise ValueError(f"{name} is not a number: {raw!r}") from exc
    if not value.is_finite() or value < 0:
        raise ValueError(f"{name} must be a non-negative number")
    return value


def _int(env: Mapping[str, str], name: str, default: int, low: int, high: int) -> int:
    raw = env.get(name, "").strip()
    try:
        value = int(raw) if raw else default
    except ValueError as exc:
        raise ValueError(f"{name} is not an integer: {raw!r}") from exc
    if not low <= value <= high:
        raise ValueError(f"{name} must be between {low} and {high}")
    return value


def meter_from_env(
    scope: str,
    default_cap_usd: str,
    default_max_output_tokens: int,
    *,
    input_price_env: str = "LLM_PRICE_INPUT_PER_MTOK",
    output_price_env: str | None = "LLM_PRICE_OUTPUT_PER_MTOK",
    max_output_env: str | None = "LLM_MAX_OUTPUT_TOKENS",
    env: Mapping[str, str] | None = None,
    clock: Callable[[], datetime] | None = None,
) -> Meter:
    """Build a Meter from environment variables. Never raises: a bad configuration yields
    a Meter whose `call` raises BudgetUnavailable (fail closed).

    LLM_BUDGET_DB (default .llm-budget/budget.db), LLM_BUDGET_USD (cap per cycle),
    LLM_BUDGET_CYCLE_DAY (1-31, default 1), LLM_BUDGET_TZ (default America/Sao_Paulo),
    LLM_BUDGET_ALERT_CMD (optional command; message is appended as last argument),
    prices in US$ per million tokens (no built-in default), max output tokens.
    """
    env = os.environ if env is None else env
    try:
        cap = _money(env, "LLM_BUDGET_USD", default_cap_usd)
        price = Price(
            input=_money(env, input_price_env),
            output=_money(env, output_price_env) if output_price_env else Decimal(0),
        )
        max_output = (
            _int(env, max_output_env, default_max_output_tokens, 1, 100_000)
            if max_output_env
            else default_max_output_tokens
        )
        alert_cmd = env.get("LLM_BUDGET_ALERT_CMD", "").strip()
        kwargs = {
            "cycle_start_day": _int(env, "LLM_BUDGET_CYCLE_DAY", 1, 1, 31),
            "tz": env.get("LLM_BUDGET_TZ", "").strip() or "America/Sao_Paulo",
            "alert_hook": command_hook(shlex.split(alert_cmd)) if alert_cmd else log_hook,
        }
        if clock is not None:
            kwargs["clock"] = clock
        budget = Budget(env.get("LLM_BUDGET_DB", "").strip() or DEFAULT_DB, {scope: cap}, **kwargs)
    except (ValueError, KeyError) as exc:  # ZoneInfoNotFoundError is a KeyError
        return Meter(None, scope, None, default_max_output_tokens, error=str(exc))
    return Meter(budget, scope, price, max_output)
