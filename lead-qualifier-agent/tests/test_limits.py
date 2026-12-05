import asyncio
import json
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient

from qualifier.api import DemoProvider, create_app
from qualifier.core import SAFE_HANDOFF


@pytest.fixture(autouse=True)
def demo_environment(monkeypatch):
    for name in ("LLM_ENABLED", "TRUSTED_PROXY", "RATE_PER_MIN", "DAILY_CAP", "MAX_BODY_BYTES", "REQUEST_TIMEOUT_S"):
        monkeypatch.delenv(name, raising=False)


def test_default_demo_never_calls_http(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Demo mode must not call HTTP providers")

    monkeypatch.setattr(httpx, "post", forbidden)
    response = TestClient(create_app()).post("/qualify", json={"message": "Ana Souza"})
    assert response.status_code == 200
    assert response.headers["X-Demo-Mode"] == "1"
    assert response.json()["lead"]["name"] == "Ana Souza"


def test_complete_demo_conversation():
    client = TestClient(create_app())
    history = []
    for message in ["Meu nome é Ana Souza", "Oficina Horizonte", "R$ 150.000,00", "Cobrança indevida", "WhatsApp"]:
        response = client.post("/qualify", json={"history": history, "message": message})
        assert response.status_code == 200
        result = response.json()
        history.extend([
            {"role": "user", "content": message},
            {"role": "assistant", "content": result["reply"], "field": result["next_field"]},
        ])
    assert result["qualified"] is True
    assert result["handoff"] == {
        "name": "Ana Souza", "company": "Oficina Horizonte", "debt_amount": "150000.00",
        "situation": "Cobrança indevida", "channel": "WhatsApp",
    }


@pytest.mark.parametrize(("field", "message", "expected"), [
    ("name, company", "sou a Ana Souza", {"name": "Ana Souza"}),
    ("name", "Ana123", {}),
    ("company, situation", "  Oficina Horizonte! ", {"company": "Oficina Horizonte"}),
    ("debt_amount", "150 mil", {"debt_amount": "150000"}),
    ("debt_amount", "R$ 1.234,56", {"debt_amount": "1234,56"}),
    ("debt_amount", "não sei", {}),
    ("channel", "prefiro e-mail", {"channel": "E-mail"}),
    ("channel", "telefone", {"channel": "Telefone"}),
    ("channel", "carta", {}),
])
def test_demo_extraction(field, message, expected):
    prompt = f"Campos ausentes: {field}\nMensagem do lead: {message}"
    assert json.loads(DemoProvider().reply("", prompt)) == expected


@pytest.mark.parametrize(("message", "expected"), [
    ("oi", None),
    ("bom dia", None),
    ("quanto custa os honorários?", None),
    ("Maria Souza", "Maria Souza"),
    ("Maria da Silva", "Maria da Silva"),
    ("meu nome é joão pereira", "joão pereira"),
    ("Olá", None),
    ("Bom Dia", None),
    ("Maria Souza?", None),
    ("Honorários Advocaticios", None),
    ("me chamo joão pereira", "joão pereira"),
    ("sou o João Pereira", "João Pereira"),
    ("Maria", None),
    ("maria souza", None),
    ("Ana Beatriz Maria Souza Silva Santos", None),
])
def test_demo_name_extraction(message, expected):
    response = TestClient(create_app()).post("/qualify", json={"history": [], "message": message})
    assert response.status_code == 200
    assert response.json()["lead"]["name"] == expected


def test_body_limit_allows_full_history():
    payload = {"history": [{"role": "user", "content": "x" * 1000}] * 20, "message": "Maria Souza"}
    response = TestClient(create_app()).post("/qualify", json=payload)
    assert response.status_code == 200


def test_demo_input_guard():
    result = TestClient(create_app()).post("/qualify", json={"message": "Quanto custa?"}).json()
    assert result["needs_handoff"] is True
    assert result["reply"] == SAFE_HANDOFF


def test_rate_limit_and_last_forwarded_ip(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY", "1")
    now = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)
    client = TestClient(create_app(clock=lambda: now))
    headers = {"X-Forwarded-For": "spoofed, 192.0.2.1"}
    for _ in range(20):
        assert client.post("/qualify", json={"message": "Ana"}, headers=headers).status_code == 200
    response = client.post("/qualify", json={"message": "Ana"}, headers={"X-Forwarded-For": "changed, 192.0.2.1"})
    assert response.status_code == 429
    assert response.json() == {"detail": "Muitas requisições. Tente de novo em instantes."}
    assert response.headers["Retry-After"] == "60"
    assert response.headers["X-Demo-Mode"] == "1"
    assert client.post("/qualify", json={"message": "Ana"}, headers={"X-Forwarded-For": "192.0.2.2"}).status_code == 200
    now += timedelta(seconds=60)
    assert client.post("/qualify", json={"message": "Ana"}, headers=headers).status_code == 200


def test_forwarded_header_ignored_without_trust(monkeypatch):
    monkeypatch.setenv("RATE_PER_MIN", "1")
    client = TestClient(create_app())
    assert client.post("/qualify", json={"message": "Ana"}, headers={"X-Forwarded-For": "192.0.2.1"}).status_code == 200
    assert client.post("/qualify", json={"message": "Ana"}, headers={"X-Forwarded-For": "192.0.2.2"}).status_code == 429


def test_daily_cap_resets_at_sao_paulo_midnight(monkeypatch):
    monkeypatch.setenv("DAILY_CAP", "1")
    now = datetime(2026, 12, 6, 2, 59, tzinfo=timezone.utc)
    client = TestClient(create_app(clock=lambda: now))
    assert client.post("/qualify", json={"message": "Ana"}).status_code == 200
    response = client.post("/qualify", json={"message": "Ana"})
    assert response.status_code == 503
    assert response.json() == {"detail": "A demonstração atingiu o limite de hoje. Volte amanhã."}
    now += timedelta(minutes=1)
    assert client.post("/qualify", json={"message": "Ana"}).status_code == 200


def test_body_limit():
    response = TestClient(create_app()).post("/qualify", content=b"x" * 32769)
    assert response.status_code == 413
    assert response.headers["X-Demo-Mode"] == "1"


def test_streamed_body_limit_stops_reading():
    app = create_app()
    chunks = iter([b"x" * 16384, b"x" * 16384, b"x", b"unread"])
    responses = []

    async def receive():
        return {"type": "http.request", "body": next(chunks), "more_body": True}

    async def send(message):
        responses.append(message)

    asyncio.run(app({"type": "http", "method": "POST", "path": "/qualify", "headers": [], "client": ("192.0.2.1", 1234)}, receive, send))
    assert responses[0]["status"] == 413
    assert next(chunks) == b"unread"


@pytest.mark.parametrize("payload", [
    {"message": ""}, {"message": "x" * 1001},
    {"message": "Ana", "history": [{"role": "user", "content": "Ana"}] * 21},
    {"message": "Ana", "history": [{"role": "user", "content": "x" * 1001}]},
])
def test_input_validation(payload):
    response = TestClient(create_app()).post("/qualify", json=payload)
    assert response.status_code == 422
    assert response.headers["X-Demo-Mode"] == "1"


def test_health_exempt_and_reset(monkeypatch):
    monkeypatch.setenv("RATE_PER_MIN", "1")
    monkeypatch.setenv("DAILY_CAP", "1")
    app = create_app()
    client = TestClient(app)
    for _ in range(25):
        response = client.get("/healthz")
        assert response.status_code == 200
        assert response.json() == {"status": "ok", "llm_enabled": False}
        assert response.headers["X-Demo-Mode"] == "1"
    assert client.post("/qualify", json={"message": "Ana"}).status_code == 200
    assert client.get("/healthz").status_code == 200
    app.state.limits.reset()
    assert client.post("/qualify", json={"message": "Ana"}).status_code == 200


def test_timeout_of_sync_handler(monkeypatch):
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "0.02")
    app = create_app()

    @app.get("/slow")
    def slow():
        time.sleep(0.2)
        return {"ok": True}

    response = TestClient(app).get("/slow")
    assert response.status_code == 504
    assert response.json() == {"detail": "A demonstração demorou demais. Tente novamente em instantes."}
    assert response.headers["X-Demo-Mode"] == "1"


def test_llm_requires_explicit_enable(monkeypatch):
    monkeypatch.setenv("LLM_ENABLED", "true")
    calls = []

    def reply(self, system, message):
        calls.append(message)
        return '{"name": "Ana"}'

    monkeypatch.setattr("qualifier.api.OpenAIProvider.reply", reply)
    client = TestClient(create_app())
    response = client.post("/qualify", json={"message": "Ana"})
    assert response.status_code == 200
    assert "X-Demo-Mode" not in response.headers
    assert len(calls) == 1
    assert client.get("/healthz").json()["llm_enabled"] is True


def test_demo_header_on_unhandled_error():
    app = create_app()

    @app.get("/broken")
    def broken():
        raise RuntimeError("simulated failure")

    response = TestClient(app, raise_server_exceptions=False).get("/broken")
    assert response.status_code == 500
    assert response.headers["X-Demo-Mode"] == "1"


def test_sliding_window_keeps_recent_requests():
    now = datetime(2026, 12, 5, 12, tzinfo=timezone.utc)
    client = TestClient(create_app(clock=lambda: now))
    assert client.post("/qualify", json={"message": "Ana"}).status_code == 200
    now += timedelta(seconds=30)
    for _ in range(19):
        assert client.post("/qualify", json={"message": "Ana"}).status_code == 200
    now += timedelta(seconds=30)
    assert client.post("/qualify", json={"message": "Ana"}).status_code == 200
    response = client.post("/qualify", json={"message": "Ana"})
    assert response.status_code == 429
    assert response.headers["Retry-After"] == "30"


def test_declared_body_limit_does_not_read():
    responses = []

    async def receive():
        pytest.fail("Oversized Content-Length must be rejected before reading")

    async def send(message):
        responses.append(message)

    scope = {
        "type": "http", "method": "POST", "path": "/qualify",
        "headers": [(b"content-length", b"32769")], "client": ("192.0.2.1", 1234),
    }
    asyncio.run(create_app()(scope, receive, send))
    assert responses[0]["status"] == 413
