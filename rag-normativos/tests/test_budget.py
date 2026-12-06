from decimal import Decimal
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from llm_budget import meter_from_env

from rag_normativos.api import create_app
from rag_normativos.core import (
    BUDGET_EXHAUSTED,
    BUDGET_SCOPE,
    BUDGET_UNAVAILABLE,
    Index,
    load_corpus,
)

ROOT = Path(__file__).parent.parent
QUESTION = {"question": "Qual o mandato dos membros do conselho deliberativo?"}
ANSWER = "Segundo o Art. 12 da LC 108/2001, o mandato é de quatro anos."


@pytest.fixture
def llm_env(monkeypatch, tmp_path):
    """LLM mode with a budget DB in tmp and prices of US$ 1 per million tokens."""
    db = tmp_path / "budget" / "budget.db"
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("AUDIT_LOG", "")
    monkeypatch.setenv("DATA_DIR", str(ROOT / "data"))
    monkeypatch.setenv("INDEX_PATH", str(tmp_path / "missing.json"))
    monkeypatch.setenv("LLM_BUDGET_DB", str(db))
    monkeypatch.setenv("LLM_BUDGET_USD", "25")
    monkeypatch.setenv("LLM_PRICE_INPUT_PER_MTOK", "1")
    monkeypatch.setenv("LLM_PRICE_OUTPUT_PER_MTOK", "1")
    monkeypatch.setenv("EMBED_PRICE_PER_MTOK", "1")
    for name in ("MIN_SCORE", "TRUSTED_PROXY", "LLM_MAX_OUTPUT_TOKENS", "LLM_BUDGET_ALERT_CMD"):
        monkeypatch.delenv(name, raising=False)
    return db


@pytest.fixture
def llm_http(monkeypatch):
    """HTTP boundary of the model provider: records requests, answers with usage."""
    calls: list[tuple[str, dict]] = []

    def post(url, headers=None, json=None, timeout=None):
        calls.append((url, json))
        request = httpx.Request("POST", url)
        if url.endswith("/embeddings"):
            data = [{"embedding": [1.0, 0.0]} for _ in json["input"]]
            return httpx.Response(200, json={"data": data, "usage": {"prompt_tokens": 1_000_000}}, request=request)
        body = {"choices": [{"message": {"content": ANSWER}}],
                "usage": {"prompt_tokens": 2_000_000, "completion_tokens": 1_000_000}}
        return httpx.Response(200, json=body, request=request)

    monkeypatch.setattr(httpx, "post", post)
    return calls


def spent() -> Decimal:
    return meter_from_env(BUDGET_SCOPE, "25", 1).budget.status(BUDGET_SCOPE)["spent"]


def test_llm_call_is_reserved_and_settled(llm_env, llm_http):
    response = TestClient(create_app()).post("/ask", json=QUESTION)
    assert response.status_code == 200 and response.json()["grounded"]
    assert len(llm_http) == 1 and llm_http[0][1]["max_tokens"] == 600
    assert spent() == Decimal(3)  # 2M input + 1M output tokens at US$ 1/M
    assert llm_env.exists()


def test_exhausted_budget_fails_closed(llm_env, llm_http, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "0.0001")
    response = TestClient(create_app()).post("/ask", json=QUESTION)
    assert response.status_code == 503
    assert response.json() == {"detail": BUDGET_EXHAUSTED}
    assert llm_http == []


@pytest.mark.parametrize("broken", ["missing_price", "unwritable_db"])
def test_unavailable_budget_fails_closed(llm_env, llm_http, monkeypatch, tmp_path, broken):
    if broken == "missing_price":
        monkeypatch.delenv("LLM_PRICE_INPUT_PER_MTOK")
    else:
        (tmp_path / "file").write_text("")
        monkeypatch.setenv("LLM_BUDGET_DB", str(tmp_path / "file" / "budget.db"))
    response = TestClient(create_app()).post("/ask", json=QUESTION)
    assert response.status_code == 503
    assert response.json() == {"detail": BUDGET_UNAVAILABLE}
    assert llm_http == []


def test_restart_preserves_spend(llm_env, llm_http, monkeypatch):
    monkeypatch.setenv("LLM_BUDGET_USD", "3.001")  # room for one call's worst case, not two
    assert TestClient(create_app()).post("/ask", json=QUESTION).status_code == 200
    restarted = TestClient(create_app())  # new app, same DB: US$ 3 already spent
    response = restarted.post("/ask", json=QUESTION)
    assert response.status_code == 503 and response.json() == {"detail": BUDGET_EXHAUSTED}
    assert len(llm_http) == 1


def test_query_embedding_is_metered(llm_env, llm_http, monkeypatch, tmp_path):
    path = tmp_path / "chunks.json"
    chunks = load_corpus(ROOT / "data")
    vectors = [[1.0, 0.0] if c.artigo == "Art. 12" and "108" in c.norma else [0.0, 1.0] for c in chunks]
    Index(chunks, vectors).save(path)
    monkeypatch.setenv("INDEX_PATH", str(path))
    response = TestClient(create_app()).post("/ask", json=QUESTION)
    assert response.status_code == 200
    assert [url.rsplit("/", 1)[1] for url, _ in llm_http] == ["embeddings", "completions"]
    assert spent() == Decimal(4)


def test_demo_mode_never_touches_budget(llm_env, monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "false")
    monkeypatch.setenv("LLM_BUDGET_USD", "0")
    monkeypatch.setattr(httpx, "post", lambda *a, **k: pytest.fail("demo must not call HTTP"))
    assert TestClient(create_app()).post("/ask", json=QUESTION).status_code == 200
    assert not llm_env.parent.exists()


def test_cli_fails_closed(llm_env, llm_http, monkeypatch):
    from rag_normativos.cli import main

    monkeypatch.setenv("LLM_BUDGET_USD", "0")
    monkeypatch.setattr("sys.argv", ["rag-normativos", "ask", QUESTION["question"]])
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == BUDGET_EXHAUSTED and llm_http == []
