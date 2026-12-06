import asyncio
import json
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from rag_normativos.api import create_app
from rag_normativos.core import NOT_FOUND, DemoProvider, Index, answer, load_corpus
from rag_normativos.limits import LimitsMiddleware

ROOT = Path(__file__).parent.parent
QUESTION = {"question": "Qual o mandato dos membros do conselho deliberativo?"}


@pytest.fixture(autouse=True)
def demo_env(monkeypatch):
    monkeypatch.delenv("LLM_ENABLED", raising=False)
    monkeypatch.setenv("AUDIT_LOG", "")
    monkeypatch.setenv("DATA_DIR", str(ROOT / "data"))
    monkeypatch.setenv("RATE_PER_MIN", "20")
    monkeypatch.setenv("DAILY_CAP", "500")
    monkeypatch.setenv("MAX_BODY_BYTES", "8192")
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "20")
    monkeypatch.delenv("TRUSTED_PROXY", raising=False)
    monkeypatch.delenv("MIN_SCORE", raising=False)

    def no_http(*args, **kwargs):
        pytest.fail("Demo mode must never call LLM or embeddings endpoints")

    monkeypatch.setattr(httpx, "post", no_http)


@pytest.mark.parametrize("enabled", [None, "false"])
def test_default_demo_is_deterministic_grounded_and_offline(monkeypatch, enabled):
    if enabled is not None:
        monkeypatch.setenv("LLM_ENABLED", enabled)
    client = TestClient(create_app())
    response = client.post("/ask", json=QUESTION)
    assert response.status_code == 200
    assert response.headers["X-Demo-Mode"] == "1"
    result = response.json()
    assert result["answer"].startswith("[Modo demonstração, sem IA generativa] ")
    assert "Segundo o Art. 12 da LC 108/2001:" in result["answer"]
    assert "quatro anos" in result["answer"]
    assert result["grounded"] is True
    assert [(c["norma"], c["artigo"]) for c in result["citations"]] == [("LC 108/2001", "Art. 12")]
    assert client.post("/ask", json=QUESTION).json() == result
    refused = client.post("/ask", json={"question": "Qual a capital da França?"}).json()
    assert refused == {"answer": NOT_FOUND, "citations": [], "grounded": False}


def test_demo_ignores_saved_vectors_and_loads_index_once(monkeypatch, tmp_path):
    path = tmp_path / "chunks.json"
    chunks = load_corpus(ROOT / "data")
    Index(chunks, [[1.0, 0.0] for _ in chunks]).save(path)
    monkeypatch.setenv("INDEX_PATH", str(path))
    client = TestClient(create_app())

    def no_load(*args, **kwargs):
        pytest.fail("Requests must reuse the loaded BM25 index")

    monkeypatch.setattr("rag_normativos.api.load_index", no_load)
    monkeypatch.setattr("rag_normativos.core.load_corpus", no_load)
    response = client.post("/ask", json=QUESTION)
    assert response.status_code == 200 and response.json()["grounded"]


def test_demo_extraction_does_not_cite_external_cross_references():
    chunks = load_corpus(ROOT / "data")
    result = answer(chunks[0].text, Index(chunks), DemoProvider())
    assert result.grounded and result.citations


def test_empty_audit_log_creates_no_files(monkeypatch, tmp_path):
    client = TestClient(create_app())
    monkeypatch.chdir(tmp_path)
    assert client.post("/ask", json=QUESTION).status_code == 200
    assert list(tmp_path.iterdir()) == []


def test_enabled_mode_uses_existing_provider(monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "true")
    monkeypatch.setenv("INDEX_PATH", str(ROOT / "missing.json"))
    calls = []

    def reply(self, system, user):
        calls.append(user)
        return "Segundo o Art. 12 da LC 108/2001, o mandato é de quatro anos."

    monkeypatch.setattr("rag_normativos.api.OpenAICompatible.reply", reply)
    client = TestClient(create_app())
    response = client.post("/ask", json=QUESTION)
    assert response.status_code == 200 and response.json()["grounded"]
    assert "X-Demo-Mode" not in response.headers
    assert len(calls) == 1
    assert client.get("/healthz").json() == {"status": "ok", "llm_enabled": True}


def test_rate_limit_uses_last_forwarded_ip_when_trusted(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY", "1")
    client = TestClient(create_app())
    headers = {"X-Forwarded-For": "spoofed, 203.0.113.1"}
    for _ in range(20):
        assert client.post("/ask", json=QUESTION, headers=headers).status_code == 200
    response = client.post("/ask", json=QUESTION, headers={"X-Forwarded-For": "different, 203.0.113.1"})
    assert response.status_code == 429
    assert response.json() == {"detail": "Muitas requisições. Tente de novo em instantes."}
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert response.headers["X-Demo-Mode"] == "1"
    assert client.post("/ask", json=QUESTION, headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 200


def test_forwarded_ip_is_ignored_by_default():
    client = TestClient(create_app())
    for i in range(20):
        assert client.post("/ask", json=QUESTION, headers={"X-Forwarded-For": f"203.0.113.{i}"}).status_code == 200
    assert client.post("/ask", json=QUESTION, headers={"X-Forwarded-For": "203.0.113.99"}).status_code == 429


def test_rate_window_is_sliding(monkeypatch):
    monkeypatch.setenv("RATE_PER_MIN", "2")
    now = [0.0]
    client = TestClient(create_app(monotonic=lambda: now[0]))
    assert client.post("/ask", json=QUESTION).status_code == 200
    now[0] = 30
    assert client.post("/ask", json=QUESTION).status_code == 200
    now[0] = 59
    assert client.post("/ask", json=QUESTION).status_code == 429
    now[0] = 60
    assert client.post("/ask", json=QUESTION).status_code == 200
    assert client.post("/ask", json=QUESTION).status_code == 429


def test_daily_cap_resets_at_sao_paulo_midnight(monkeypatch):
    monkeypatch.setenv("DAILY_CAP", "2")
    monkeypatch.setenv("TRUSTED_PROXY", "1")
    now = [datetime(2026, 12, 5, 23, 59, tzinfo=timezone.utc)]
    client = TestClient(create_app(clock=lambda: now[0]))
    assert client.post("/ask", json=QUESTION).status_code == 200
    assert client.post("/ask", json=QUESTION, headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 200
    now[0] += timedelta(minutes=2)
    response = client.post("/ask", json=QUESTION)
    assert response.status_code == 503
    assert response.json() == {"detail": "A demonstração atingiu o limite de hoje. Volte amanhã."}
    assert response.headers["X-Demo-Mode"] == "1"
    now[0] = datetime(2026, 12, 6, 3, tzinfo=timezone.utc)
    assert client.post("/ask", json=QUESTION).status_code == 200


@pytest.mark.parametrize("declared_length", [True, False])
def test_large_body_returns_413(declared_length):
    payload = json.dumps({"question": "x" * 9000}).encode()
    content = payload if declared_length else iter([payload])
    response = TestClient(create_app()).post("/ask", content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 413
    assert response.headers["X-Demo-Mode"] == "1"


@pytest.mark.parametrize("declared_length", [True, False])
def test_oversized_body_stops_reading_early(declared_length):
    reads = []
    messages = []

    async def receive():
        reads.append(True)
        return {"type": "http.request", "body": b"x" * 5000, "more_body": True}

    async def handler(scope, receive, send):
        pytest.fail("Oversized body must not reach the app")

    async def send(message):
        messages.append(message)

    scope = {"type": "http", "method": "POST", "path": "/ask", "client": ("127.0.0.1", 1234),
             "headers": [(b"content-length", b"15000")] if declared_length else []}
    asyncio.run(LimitsMiddleware(handler, llm_enabled=False)(scope, receive, send))
    assert messages[0]["status"] == 413
    assert len(reads) == (0 if declared_length else 2)


@pytest.mark.parametrize("length,status", [(2, 422), (3, 200), (500, 200), (501, 422)])
def test_question_length_validation(length, status):
    response = TestClient(create_app()).post("/ask", json={"question": "x" * length})
    assert response.status_code == status
    assert response.headers["X-Demo-Mode"] == "1"


def test_healthz_neither_counts_nor_blocks(monkeypatch):
    monkeypatch.setenv("RATE_PER_MIN", "1")
    monkeypatch.setenv("DAILY_CAP", "1")
    client = TestClient(create_app())
    for _ in range(3):
        response = client.get("/healthz")
        assert response.json() == {"status": "ok", "llm_enabled": False}
        assert response.headers["X-Demo-Mode"] == "1"
    assert client.post("/ask", json=QUESTION).status_code == 200
    assert client.post("/ask", json=QUESTION).status_code == 429
    assert client.get("/healthz").status_code == 200


@pytest.mark.parametrize("path,status", [("/missing", 404), ("/ask", 405)])
def test_demo_header_on_http_errors(path, status):
    response = TestClient(create_app()).get(path)
    assert response.status_code == status
    assert response.headers["X-Demo-Mode"] == "1"


def test_demo_header_on_internal_error(monkeypatch):
    def fail(*args):
        raise RuntimeError("simulated error")

    monkeypatch.setattr("rag_normativos.api.ask", fail)
    response = TestClient(create_app(), raise_server_exceptions=False).post("/ask", json=QUESTION)
    assert response.status_code == 500
    assert response.headers["X-Demo-Mode"] == "1"


@pytest.mark.parametrize("content_length", ["invalid", "-1"])
def test_invalid_content_length_is_rejected(content_length):
    response = TestClient(create_app()).post("/ask", json=QUESTION, headers={"Content-Length": content_length})
    assert response.status_code == 400
    assert response.headers["X-Demo-Mode"] == "1"


def test_timeout_returns_504_for_synchronous_handler(monkeypatch):
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "0.05")
    finished = threading.Event()

    def slow(*args):
        finished.wait(timeout=1)
        return {"answer": "slow", "citations": [], "grounded": False}

    monkeypatch.setattr("rag_normativos.api.ask", slow)
    client = TestClient(create_app())
    start = time.monotonic()
    try:
        response = client.post("/ask", json=QUESTION)
        assert response.status_code == 504
        assert response.json() == {"detail": "A requisição demorou demais. Tente novamente em instantes."}
        assert response.headers["X-Demo-Mode"] == "1"
        assert time.monotonic() - start < 0.5
    finally:
        finished.set()
