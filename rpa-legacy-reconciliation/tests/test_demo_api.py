import asyncio
import json
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import Error, sync_playwright

from rpa_legacy.demo_api import JobTimeout, create_app, run_in_child
from rpa_legacy.limits import LimitsMiddleware

BODY = {"competencia": "2026-10"}
FAKE_RESULT = {"resumo": {"Conciliado": 1}, "linhas": [], "passos": []}


@pytest.fixture(autouse=True)
def demo_env(monkeypatch):
    monkeypatch.setenv("LEGACY_USER", "demo")
    monkeypatch.setenv("LEGACY_PASSWORD", "test")
    monkeypatch.setenv("RATE_PER_MIN", "100")
    monkeypatch.setenv("DAILY_CAP", "100")
    monkeypatch.setenv("MAX_BODY_BYTES", "8192")
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "150")
    monkeypatch.setenv("QUEUE_MAX", "2")
    monkeypatch.delenv("TRUSTED_PROXY", raising=False)


@pytest.fixture
def browser_available():
    with sync_playwright() as p:
        try:
            p.chromium.launch(headless=True).close()
        except Error:
            if not p.chromium.executable_path or not __import__("pathlib").Path(p.chromium.executable_path).exists():
                pytest.skip("Playwright Chromium is not installed")
            raise


def fake(result=FAKE_RESULT):
    return lambda competencia, folha: result


@pytest.mark.e2e
def test_reconcile_runs_real_robot_with_default_payroll(browser_available):
    response = TestClient(create_app()).post("/reconcile", json=BODY)
    assert response.status_code == 200
    assert response.headers["X-Demo-Mode"] == "1"
    data = response.json()
    assert data["competencia"] == "2026-10"
    assert data["resumo"] == {"Ausente na folha": 1, "Ausente no sistema": 1, "Conciliado": 2, "Divergência de valor": 2}
    rows = {row["participante"]: row for row in data["linhas"]}
    assert rows["P002"] == {"participante": "P002", "competencia": "2026-10", "situacao": "Divergência de valor", "sistema": "205.00", "folha": "200.00"}
    assert rows["P005"]["folha"] is None and rows["P006"]["sistema"] is None
    assert [(s["step"], s["outcome"]) for s in data["passos"]] == [("login", "success"), ("consulta", "success"), ("exportacao", "success")]
    assert data["duracao"] > 0


@pytest.mark.e2e
def test_payroll_in_body_changes_result(browser_available):
    folha = [{"participant_id": p, "valor": v} for p, v in [("P001", "100.00"), ("P002", "205"), ("P003", "150.5"), ("P004", "300"), ("P005", "99")]]
    data = TestClient(create_app()).post("/reconcile", json={**BODY, "folha": folha}).json()
    assert data["resumo"] == {"Conciliado": 4, "Divergência de valor": 1}
    assert {r["participante"]: r["folha"] for r in data["linhas"]}["P003"] == "150.50"


@pytest.mark.parametrize("body", [
    {"competencia": "2026-13"},
    {"competencia": "outubro"},
    {},
    {**BODY, "folha": [{"participant_id": "X1", "valor": "1"}]},
    {**BODY, "folha": [{"participant_id": "P001", "valor": "-1"}]},
    {**BODY, "folha": [{"participant_id": "P001", "valor": "1.234"}]},
    {**BODY, "folha": [{"participant_id": "P001", "valor": "1000000.01"}]},
    {**BODY, "folha": [{"participant_id": "P001", "valor": "1"}, {"participant_id": "P001", "valor": "2"}]},
    {**BODY, "folha": [{"participant_id": f"P{i:03d}", "valor": "1"} for i in range(51)]},
])
def test_invalid_input_returns_422(body):
    response = TestClient(create_app(runner=fake())).post("/reconcile", json=body)
    assert response.status_code == 422
    assert response.headers["X-Demo-Mode"] == "1"


def test_queue_limits_waiting_requests_and_frees_slot():
    release = threading.Event()
    calls = []

    def slow(competencia, folha):
        calls.append(competencia)
        release.wait(10)
        return FAKE_RESULT

    async def scenario():
        app = create_app(runner=slow)
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://t") as client:
            post = lambda: client.post("/reconcile", json=BODY)
            first = [asyncio.create_task(post()) for _ in range(3)]  # 1 running + 2 waiting
            await asyncio.sleep(0.3)
            busy = await post()
            assert busy.status_code == 503
            assert busy.headers["Retry-After"]
            assert "ocupada" in busy.json()["detail"]
            assert len(calls) == 1
            release.set()
            assert [r.status_code for r in await asyncio.gather(*first)] == [200, 200, 200]
            assert (await post()).status_code == 200

    asyncio.run(scenario())


def test_job_timeout_returns_504_and_releases_slot():
    slow_first = [True]

    def runner(competencia, folha):
        if slow_first.pop() if slow_first else False:
            return run_in_child(_sleep, (30,), 0.5)
        return FAKE_RESULT

    client = TestClient(create_app(runner=runner))
    started = time.monotonic()
    response = client.post("/reconcile", json=BODY)
    assert response.status_code == 504
    assert time.monotonic() - started < 10
    assert client.post("/reconcile", json=BODY).status_code == 200


def test_killed_job_leaves_nothing_in_temp_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with pytest.raises(JobTimeout):
        run_in_child(_write_and_sleep, (), 2)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("env,message", [
    ({"REQUEST_TIMEOUT_S": "90"}, "REQUEST_TIMEOUT_S"),
    ({"JOB_TIMEOUT_S": "50", "QUEUE_MAX": "2", "REQUEST_TIMEOUT_S": "150"}, "REQUEST_TIMEOUT_S"),
])
def test_inconsistent_timeouts_refuse_startup(monkeypatch, env, message):
    for key, value in env.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError, match=message):
        create_app(runner=fake())


@pytest.mark.parametrize("body", [
    {"competencia": "٢٠٢٦-١٠"},
    {**BODY, "folha": [{"participant_id": "P١٢٣", "valor": "1"}]},
])
def test_unicode_digits_are_rejected(body):
    assert TestClient(create_app(runner=fake())).post("/reconcile", json=body).status_code == 422


def test_run_in_child_kills_whole_process_group():
    import os
    import subprocess


    import tempfile
    with tempfile.TemporaryDirectory() as tmp:
        path = f"{tmp}/pid"
        with pytest.raises(JobTimeout):
            run_in_child(_spawn_grandchild, (path,), 2)
        pid = int(open(path).read())
        time.sleep(0.3)
        with pytest.raises(ProcessLookupError):
            os.kill(pid, 0)


def _write_and_sleep(workdir):
    import pathlib
    pathlib.Path(workdir, "leftover").write_text("x")
    with tempfile.TemporaryDirectory():
        time.sleep(60)


def _spawn_grandchild(workdir, path):
    import subprocess
    proc = subprocess.Popen(["sleep", "60"])
    with open(path, "w") as stream:
        stream.write(str(proc.pid))
    time.sleep(60)


def test_rate_limit_per_ip(monkeypatch):
    monkeypatch.setenv("RATE_PER_MIN", "5")
    monkeypatch.setenv("TRUSTED_PROXY", "1")
    client = TestClient(create_app(runner=fake()))
    headers = {"X-Forwarded-For": "spoofed, 203.0.113.1"}
    for _ in range(5):
        assert client.post("/reconcile", json=BODY, headers=headers).status_code == 200
    response = client.post("/reconcile", json=BODY, headers={"X-Forwarded-For": "other, 203.0.113.1"})
    assert response.status_code == 429
    assert 1 <= int(response.headers["Retry-After"]) <= 60
    assert response.headers["X-Demo-Mode"] == "1"
    assert client.post("/reconcile", json=BODY, headers={"X-Forwarded-For": "203.0.113.2"}).status_code == 200


def test_daily_cap_resets_at_sao_paulo_midnight(monkeypatch):
    monkeypatch.setenv("DAILY_CAP", "2")
    now = [datetime(2026, 12, 5, 23, 59, tzinfo=timezone.utc)]
    client = TestClient(create_app(clock=lambda: now[0], runner=fake()))
    assert client.post("/reconcile", json=BODY).status_code == 200
    assert client.post("/reconcile", json=BODY).status_code == 200
    now[0] += timedelta(minutes=2)
    response = client.post("/reconcile", json=BODY)
    assert response.status_code == 503
    assert response.json() == {"detail": "A demonstração atingiu o limite de hoje. Volte amanhã."}
    now[0] = datetime(2026, 12, 6, 3, tzinfo=timezone.utc)
    assert client.post("/reconcile", json=BODY).status_code == 200


@pytest.mark.parametrize("declared_length", [True, False])
def test_large_body_returns_413(declared_length):
    payload = json.dumps({"competencia": "2026-10", "pad": "x" * 9000}).encode()
    content = payload if declared_length else iter([payload])
    response = TestClient(create_app(runner=fake())).post("/reconcile", content=content, headers={"Content-Type": "application/json"})
    assert response.status_code == 413


def test_healthz_is_outside_limits(monkeypatch):
    monkeypatch.setenv("RATE_PER_MIN", "1")
    monkeypatch.setenv("DAILY_CAP", "1")
    client = TestClient(create_app(runner=fake()))
    for _ in range(3):
        response = client.get("/healthz")
        assert response.json() == {"status": "ok"}
        assert response.headers["X-Demo-Mode"] == "1"


def test_request_timeout_returns_504(monkeypatch):
    monkeypatch.setenv("REQUEST_TIMEOUT_S", "0.3")
    monkeypatch.setenv("JOB_TIMEOUT_S", "0.01")
    monkeypatch.setenv("QUEUE_MAX", "0")
    release = threading.Event()

    def slow(competencia, folha):
        release.wait(5)
        return FAKE_RESULT

    response = TestClient(create_app(runner=slow)).post("/reconcile", json=BODY)
    release.set()
    assert response.status_code == 504


def _sleep(workdir, seconds):
    time.sleep(seconds)
