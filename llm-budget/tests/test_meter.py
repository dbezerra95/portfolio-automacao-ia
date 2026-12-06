from datetime import datetime
from decimal import Decimal as D
from zoneinfo import ZoneInfo

import pytest

from llm_budget import (
    BudgetExceeded,
    BudgetUnavailable,
    input_token_bound,
    meter_from_env,
    openai_usage,
)

SP = ZoneInfo("America/Sao_Paulo")


@pytest.fixture
def env(tmp_path):
    return {
        "LLM_BUDGET_DB": str(tmp_path / "vol" / "budget.db"),
        "LLM_BUDGET_USD": "1",
        "LLM_PRICE_INPUT_PER_MTOK": "1000",  # US$ 0.001 per token: easy arithmetic
        "LLM_PRICE_OUTPUT_PER_MTOK": "2000",
        "LLM_MAX_OUTPUT_TOKENS": "100",
    }


def make(env, **kw):
    return meter_from_env("demo", "25", 50, env=env, **kw)


def test_reserves_before_send_and_settles_reported_usage(env):
    meter = make(env)
    seen = []

    def send(max_tokens):
        status = meter.budget.status("demo")
        seen.append((max_tokens, status["reserved"], status["open_count"]))
        return {"usage": {"prompt_tokens": 10, "completion_tokens": 5}, "ok": True}

    assert meter.call(send, "abc", label="t") == {
        "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        "ok": True,
    }
    # reserved = (3 bytes + 64 overhead) * 0.001 + 100 * 0.002
    assert seen == [(100, D("0.267"), 1)]
    status = meter.budget.status("demo")
    assert status["spent"] == D("0.02") and status["reserved"] == 0 and status["open_count"] == 0


def test_exceeded_budget_never_calls_send(env):
    env["LLM_BUDGET_USD"] = "0.1"
    meter = make(env)

    def send(max_tokens):
        pytest.fail("send must not run when the budget refuses")

    with pytest.raises(BudgetExceeded):
        meter.call(send, "abc")


@pytest.mark.parametrize(
    "change",
    [
        {"LLM_PRICE_INPUT_PER_MTOK": ""},
        {"LLM_PRICE_OUTPUT_PER_MTOK": "-1"},
        {"LLM_BUDGET_USD": "abc"},
        {"LLM_BUDGET_CYCLE_DAY": "32"},
        {"LLM_MAX_OUTPUT_TOKENS": "0"},
        {"LLM_BUDGET_TZ": "Nowhere/City"},
    ],
)
def test_bad_configuration_fails_closed(env, change):
    env.update(change)
    meter = make(env)

    def send(max_tokens):
        pytest.fail("send must not run with a bad configuration")

    with pytest.raises(BudgetUnavailable):
        meter.call(send, "abc")


def test_unreachable_store_fails_closed(env, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("")
    env["LLM_BUDGET_DB"] = str(blocker / "budget.db")  # parent is a file

    def send(max_tokens):
        pytest.fail("send must not run without a working budget store")

    with pytest.raises(BudgetUnavailable):
        make(env).call(send, "abc")


def test_missing_usage_is_charged_at_max(env):
    meter = make(env)
    meter.call(lambda _: {"choices": []}, "abc")
    assert meter.budget.status("demo")["spent"] == D("0.267")


def test_send_error_is_charged_at_max_and_propagates(env):
    meter = make(env)

    def send(max_tokens):
        raise RuntimeError("network")

    with pytest.raises(RuntimeError):
        meter.call(send, "abc")
    assert meter.budget.status("demo")["spent"] == D("0.267")


def test_counter_survives_restart(env):
    make(env).call(lambda _: {"usage": {"prompt_tokens": 100, "completion_tokens": 0}}, "x")
    restarted = make(env)  # fresh objects, same DB file
    assert restarted.budget.status("demo")["spent"] == D("0.1")


def test_embedding_meter_has_no_output_price(env):
    env["EMBED_PRICE_PER_MTOK"] = "1000"
    meter = make(
        env, input_price_env="EMBED_PRICE_PER_MTOK", output_price_env=None, max_output_env=None
    )
    assert meter.max_output_tokens == 50 and meter.price.output == 0
    meter.call(lambda _: {"usage": {"prompt_tokens": 7, "total_tokens": 7}}, "a", "b")
    assert meter.budget.status("demo")["spent"] == D("0.007")


def test_default_cap_and_alert_command(env, tmp_path):
    del env["LLM_BUDGET_USD"]
    out = tmp_path / "alert.txt"
    env["LLM_BUDGET_ALERT_CMD"] = f"sh -c 'printf %s \"$0\" >> {out}'"
    now = datetime(2026, 12, 6, 12, tzinfo=SP)
    meter = meter_from_env("demo", "0.5", 10, env=env, clock=lambda: now)
    assert meter.budget.status("demo")["cap"] == D("0.5")
    meter.call(lambda _: {"usage": {"prompt_tokens": 300, "completion_tokens": 0}}, "x")
    assert "60% of cap" not in out.read_text() and "50% of cap reached" in out.read_text()


def test_helpers():
    assert input_token_bound("é", "ab") == 4 + 64
    assert openai_usage({"prompt_tokens": 3}) == {"input_tokens": 3, "output_tokens": 0}
    assert openai_usage({"prompt_tokens": True}) is None
    assert openai_usage({"completion_tokens": 2}) is None
    assert openai_usage(None) is None
