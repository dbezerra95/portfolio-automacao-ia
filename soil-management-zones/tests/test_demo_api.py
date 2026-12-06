import json
import shutil
import threading
import time
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from soil_zones import cli, demo_api
from soil_zones.data import SceneSet
from soil_zones.demo_api import (
    JobError,
    create_app,
    parse_polygon,
    polygon_hash,
    run_in_child,
    run_pipeline,
)

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
OUTPUTS = ["guia-amostragem.pdf", "zonas.geojson", "pontos_coleta.geojson", "zonas_pontos.kml", "shapefile.zip",
           "zonas.png", "ndvi_relativo.png", "resumo.json"]


def circle(lon0=-47.78, lat0=-17.03, radius_m=400.0, n=48):
    """Synthetic pivot circle, ~50 ha at 400 m; not a real field."""
    angles = np.linspace(0, 2 * np.pi, n, endpoint=False)
    ring = [[round(lon0 + radius_m * np.cos(a) / (111320 * np.cos(np.radians(lat0))), 6),
             round(lat0 + radius_m * np.sin(a) / 110574, 6)] for a in angles]
    return {"type": "Polygon", "coordinates": [ring + [ring[0]]]}


@pytest.fixture(autouse=True)
def demo_env(monkeypatch, tmp_path):
    for name in ("TRUSTED_PROXY", "MAX_AREA_HA", "QUEUE_MAX", "IP_JOBS_PER_HOUR", "MAX_BODY_BYTES", "WEB_DIR"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RESULTS_DIR", str(tmp_path / "results"))
    monkeypatch.setenv("WEB_DIR", str(tmp_path / "no-web"))
    # Most tests exercise a single hourly slot; the default (3) has its own test.
    monkeypatch.setenv("IP_JOBS_PER_HOUR", "1")


@pytest.fixture
def no_network(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("network access")

    monkeypatch.setattr(cli, "load_scenes", fail)


def copy_runner(stages=demo_api.STAGES, delay=0.0):
    """Fake runner at the satellite boundary: reports the stages and copies a precomputed output."""
    calls = []

    def runner(workdir, geometry, name, on_stage):
        calls.append((geometry, name))
        for stage in stages:
            on_stage(stage)
            time.sleep(delay)
        shutil.copytree(EXAMPLES / "cristalina", workdir)

    runner.calls = calls
    return runner


def failing_runner(code):
    def runner(workdir, geometry, name, on_stage):
        on_stage("buscar_imagens")
        raise JobError(code)
    return runner


def wait(client, job_id, timeout=10):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        body = client.get(f"/api/jobs/{job_id}").json()
        if body["status"] in ("done", "failed"):
            return body
        time.sleep(0.02)
    raise AssertionError("job did not finish")


def post(client, geometry=None, ip=None, **extra):
    headers = {"X-Forwarded-For": ip} if ip else {}
    return client.post("/api/jobs", json={"poligono": geometry or circle(), **extra}, headers=headers)


# ------------------------------------------------------------------ static routes


def test_healthz_and_placeholder():
    with TestClient(create_app(runner=copy_runner())) as client:
        assert client.get("/healthz").json() == {"ok": True}
        home = client.get("/")
        assert home.status_code == 200 and "/api/examples" in home.text
        assert home.headers["X-Demo-Mode"] == "1"


def test_web_shell_served_when_present(monkeypatch, tmp_path):
    web = tmp_path / "web"
    web.mkdir()
    (web / "index.html").write_text("<p>casca</p>")
    monkeypatch.setenv("WEB_DIR", str(web))
    with TestClient(create_app(runner=copy_runner())) as client:
        assert client.get("/").text == "<p>casca</p>"
        assert client.get("/healthz").json() == {"ok": True}


def test_examples_are_three_real_and_served_without_network(no_network):
    with TestClient(create_app(runner=failing_runner("satelite_indisponivel"))) as client:
        examples = client.get("/api/examples").json()
        assert len(examples) == 3
        assert sorted(e["zonas"] for e in examples) == [1, 2, 3]
        for example in examples:
            assert example["rotulo"] == "real"
            assert set(example) == {"id", "nome", "rotulo", "area_ha", "zonas", "pontos", "centro", "poligono"}
            assert example["poligono"]["type"] == "Feature" and example["poligono"]["geometry"]["type"] == "Polygon"
            assert 0 < example["area_ha"] <= 200 and len(example["centro"]) == 2
            result = client.get(f"/api/examples/{example['id']}").json()
            assert result["id"] == example["id"]
            assert len(result["resumo"]["zonas"]) == example["zonas"]
            assert result["zonas"]["type"] == result["pontos"]["type"] == "FeatureCollection"
            assert len(result["pontos"]["features"]) == example["pontos"]
            assert set(result["arquivos"]) == {"pdf", "geojson", "kml", "shp", "zonas_png", "ndvi_png"}
            for url in result["arquivos"].values():
                response = client.get(url)
                assert response.status_code == 200 and response.content
            assert client.get(result["arquivos"]["pdf"]).content.startswith(b"%PDF")


@pytest.mark.parametrize("url", ["/api/examples/nope", "/api/jobs/nope", "/api/files/examples/nope/zonas.png",
                                 "/api/files/examples/cristalina/resumo.json", "/api/files/other/cristalina/zonas.png",
                                 "/api/files/examples/..%2F..%2Fsrc/zonas.png"])
def test_unknown_resources_are_404(url):
    with TestClient(create_app(runner=copy_runner())) as client:
        assert client.get(url).status_code == 404


# ------------------------------------------------------------------ job lifecycle


def test_job_runs_and_reports_stages():
    seen = []
    runner = copy_runner(delay=0.05)
    with TestClient(create_app(runner=runner)) as client:
        response = post(client, nome_talhao="  Talhão\x00 7  ")
        assert response.status_code == 202
        body = response.json()
        assert set(body) == {"job_id", "posicao"} and body["posicao"] == 1
        end = time.monotonic() + 10
        while (status := client.get(f"/api/jobs/{body['job_id']}").json())["status"] != "done":
            assert set(status) >= {"status", "posicao", "etapa", "eta_s"}
            if status["etapa"]:
                seen.append(status["etapa"])
            assert time.monotonic() < end
        assert set(seen) <= set(demo_api.STAGES) and seen
        assert status["etapa"] is None and status["eta_s"] == 0
        result = status["resultado"]
        assert result["id"] == body["job_id"] and result["resumo"]["zonas"]
        assert result["arquivos"]["pdf"] == f"/api/files/jobs/{body['job_id']}/guia-amostragem.pdf"
        assert client.get(result["arquivos"]["shp"]).headers["content-disposition"].startswith("attachment")
        assert client.get(result["arquivos"]["pdf"]).content.startswith(b"%PDF")
    assert runner.calls[0][1] == "Talhão 7"


def test_feature_input_and_cache_hit_does_not_count():
    runner = copy_runner()
    with TestClient(create_app(runner=runner)) as client:
        job_id = post(client).json()["job_id"]
        wait(client, job_id)
        feature = {"type": "Feature", "properties": {}, "geometry": circle()}
        again = post(client, feature)
        assert again.status_code == 200 and again.json() == {"job_id": job_id, "cache": True}
        # Same polygon with another vertex order: still a cache hit.
        rotated = circle()
        ring = rotated["coordinates"][0][:-1]
        shifted = list(reversed(ring[5:] + ring[:5]))
        rotated["coordinates"][0] = shifted + [shifted[0]]
        assert post(client, rotated).json() == {"job_id": job_id, "cache": True}
        # The cache hits did not consume the hourly slot... but the first job did.
        assert post(client, circle(radius_m=300)).status_code == 429
    assert len(runner.calls) == 1


def test_one_job_per_ip_per_hour(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY", "1")
    clock = [1000.0]
    with TestClient(create_app(runner=copy_runner(), monotonic=lambda: clock[0])) as client:
        assert post(client, ip="10.0.0.1").status_code == 202
        limited = post(client, circle(radius_m=300), ip="10.0.0.1")
        assert limited.status_code == 429
        assert limited.json() == {"erro": "limite_por_hora", "retry_after_s": 3600}
        assert limited.headers["Retry-After"] == "3600"
        # Another visitor behind the same proxy is not blocked; spoofed first hop is ignored.
        assert post(client, circle(radius_m=300), ip="1.2.3.4, 10.0.0.2").status_code == 202
        clock[0] += 3601
        assert post(client, circle(radius_m=350), ip="10.0.0.1").status_code == 202


def test_default_allows_three_jobs_per_ip_per_hour(monkeypatch):
    monkeypatch.delenv("IP_JOBS_PER_HOUR")
    monkeypatch.setenv("TRUSTED_PROXY", "1")
    with TestClient(create_app(runner=copy_runner(), monotonic=lambda: 1000.0)) as client:
        for radius in (300, 320, 340):
            assert post(client, circle(radius_m=radius), ip="10.0.0.9").status_code == 202
        assert post(client, circle(radius_m=360), ip="10.0.0.9").status_code == 429


def test_forwarded_for_ignored_without_trusted_proxy():
    with TestClient(create_app(runner=copy_runner())) as client:
        assert post(client, ip="10.0.0.1").status_code == 202
        assert post(client, circle(radius_m=300), ip="10.0.0.9").status_code == 429


@pytest.mark.parametrize("payload,detail", [
    ({"poligono": {"type": "Point", "coordinates": [0, 0]}}, "polígono GeoJSON"),
    ({"poligono": {"type": "Polygon", "coordinates": [[[0, 0], [1, 1], [0, 0]]]}}, "3 vértices"),
    ({"poligono": {"type": "Polygon", "coordinates": [[[0, 0], [0.01, 0.01], [0.01, 0], [0, 0.01], [0, 0]]]}}, "autointerseção"),
    ({"poligono": {"type": "Polygon", "coordinates": [[[200, 0], [0, 1], [1, 1], [200, 0]]]}}, "fora do intervalo"),
    ({"poligono": {"type": "Polygon", "coordinates": [[["a", 0], [0, 1], [1, 1]]]}}, "Coordenada inválida"),
    ({"poligono": circle(radius_m=30)}, "mínimo"),
    ({"poligono": circle(), "nome_talhao": 7}, "nome_talhao"),
    ([1, 2], "poligono"),
])
def test_invalid_polygon(payload, detail):
    runner = copy_runner()
    with TestClient(create_app(runner=runner)) as client:
        response = client.post("/api/jobs", json=payload)
        assert response.status_code == 400
        assert response.json()["erro"] == "poligono_invalido" and detail in response.json()["detalhe"]
    assert runner.calls == []


def test_invalid_json_and_body_limit(monkeypatch):
    monkeypatch.setenv("MAX_BODY_BYTES", "2000")
    with TestClient(create_app(runner=copy_runner())) as client:
        assert client.post("/api/jobs", content=b"{nope").json()["erro"] == "poligono_invalido"
        big = client.post("/api/jobs", json={"poligono": circle(n=400)})
        assert big.status_code == 400 and "bytes" in big.json()["detalhe"]


def test_too_many_vertices():
    with TestClient(create_app(runner=copy_runner())) as client:
        response = post(client, circle(n=600))
        assert response.status_code == 400 and "vértices" in response.json()["detalhe"]


def test_area_cap_checked_before_network(no_network):
    runner = copy_runner()
    with TestClient(create_app(runner=runner)) as client:
        response = post(client, circle(radius_m=900))  # ~254 ha
        assert response.status_code == 400
        body = response.json()
        assert body["erro"] == "area_acima_limite" and body["limite_ha"] == 200 and body["area_ha"] > 250
        # Refused polygons do not spend the hourly slot.
        assert post(client).status_code == 202
    assert len(runner.calls) == 1


def test_queue_full_and_positions(monkeypatch):
    monkeypatch.setenv("QUEUE_MAX", "2")
    monkeypatch.setenv("IP_JOBS_PER_HOUR", "10")
    gate = threading.Event()

    def blocked(workdir, geometry, name, on_stage):
        on_stage("buscar_imagens")
        gate.wait(10)
        shutil.copytree(EXAMPLES / "cristalina", workdir)

    with TestClient(create_app(runner=blocked)) as client:
        first = post(client).json()["job_id"]
        end = time.monotonic() + 5
        while client.get(f"/api/jobs/{first}").json()["status"] != "running":
            assert time.monotonic() < end
        running = client.get(f"/api/jobs/{first}").json()
        assert running["posicao"] == 0 and running["etapa"] == "buscar_imagens" and running["eta_s"] > 0
        second = post(client, circle(radius_m=300))
        third = post(client, circle(radius_m=350))
        assert (second.json()["posicao"], third.json()["posicao"]) == (1, 2)
        queued = client.get(f"/api/jobs/{third.json()['job_id']}").json()
        assert queued["status"] == "queued" and queued["eta_s"] > running["eta_s"]
        # Identical polygon in flight: shares the job, no new slot.
        assert post(client, circle(radius_m=300)).json() == second.json()
        full = post(client, circle(radius_m=320))
        assert full.status_code == 503 and full.json() == {"erro": "fila_cheia"}
        gate.set()
        for job_id in (first, second.json()["job_id"], third.json()["job_id"]):
            assert wait(client, job_id)["status"] == "done"


def test_satellite_unavailable_fails_job_and_trips_breaker(monkeypatch, no_network):
    monkeypatch.setenv("IP_JOBS_PER_HOUR", "1")
    with TestClient(create_app(runner=failing_runner("satelite_indisponivel"))) as client:
        job_id = post(client).json()["job_id"]
        body = wait(client, job_id)
        assert body["status"] == "failed" and body["erro"]["codigo"] == "satelite_indisponivel"
        assert "satélite" in body["erro"]["mensagem"] and "resultado" not in body
        # Next request: 503 while the breaker is open (slot was refunded, so it is not a 429).
        response = post(client, circle(radius_m=300))
        assert response.status_code == 503 and response.json() == {"erro": "satelite_indisponivel"}
        # Examples keep working.
        assert client.get("/api/examples/cristalina").status_code == 200


def test_timeout_fails_job_and_refunds_slot():
    with TestClient(create_app(runner=failing_runner("tempo_esgotado"))) as client:
        body = wait(client, post(client).json()["job_id"])
        assert body["erro"]["codigo"] == "tempo_esgotado"
        assert post(client).status_code == 202  # failed polygon is not cached and the slot came back


def test_unexpected_runner_error_is_failed_job():
    def broken(workdir, geometry, name, on_stage):
        raise RuntimeError("boom")

    with TestClient(create_app(runner=broken)) as client:
        body = wait(client, post(client).json()["job_id"])
        assert body["erro"] == {"codigo": "falha_processamento", "mensagem": demo_api.MESSAGES["falha_processamento"]}


# ------------------------------------------------------------------ polygon helpers


def test_parse_polygon_closes_ring_and_hash_is_order_independent():
    ring = circle()["coordinates"][0][:-1]
    open_ring = parse_polygon({"type": "Polygon", "coordinates": [ring]})
    closed = parse_polygon(circle())
    assert open_ring == closed
    assert polygon_hash(open_ring) == polygon_hash(parse_polygon({"type": "Polygon", "coordinates": [list(reversed(ring))]}))
    assert polygon_hash(closed) != polygon_hash(parse_polygon(circle(radius_m=401)))


# ------------------------------------------------------------------ child process and pipeline


def sleeper(conn, workdir, geometry, name):
    conn.send(("stage", "buscar_imagens"))
    time.sleep(30)


def season_reporter(conn, workdir, geometry, name):
    conn.send(("stage", "buscar_imagens", None))
    conn.send(("stage", "calcular_safras", (2, 3)))
    conn.send(("ok", None, None))


def test_run_in_child_forwards_season_progress(tmp_path):
    events = []
    run_in_child(tmp_path, circle(), None, lambda *event: events.append(event), timeout=20, target=season_reporter)
    assert events == [("buscar_imagens",), ("calcular_safras", (2, 3))]


def test_running_job_exposes_season_progress(monkeypatch):
    gate = threading.Event()

    def reading(workdir, geometry, name, on_stage):
        on_stage("buscar_imagens")
        on_stage("calcular_safras", (2, 3))
        gate.wait(10)
        shutil.copytree(EXAMPLES / "cristalina", workdir)

    with TestClient(create_app(runner=reading)) as client:
        job_id = post(client).json()["job_id"]
        end = time.monotonic() + 5
        while (body := client.get(f"/api/jobs/{job_id}").json())["progresso"] is None:
            assert time.monotonic() < end
        assert body["etapa"] == "calcular_safras" and body["progresso"] == {"atual": 2, "total": 3}
        gate.set()
        done = wait(client, job_id)
        assert done["status"] == "done" and done["progresso"] is None


def test_run_in_child_kills_on_timeout(tmp_path):
    stages = []
    start = time.monotonic()
    with pytest.raises(JobError) as exc:
        run_in_child(tmp_path, circle(), None, stages.append, timeout=8, target=sleeper)
    assert exc.value.code == "tempo_esgotado"
    assert stages == ["buscar_imagens"] and time.monotonic() - start < 20


@pytest.fixture
def fake_scenes(monkeypatch):
    """Planetary Computer boundary replaced by synthetic NDVI: west third persistently lower."""
    def load_scenes(bbox, shape, seasons, window, max_field_cloud, field, max_scene_cloud, field_geometry,
                    on_progress=None):
        for index in range(1, len(seasons) + 1):
            if on_progress is not None:
                on_progress(index, len(seasons))
        rows, cols = shape
        stack = np.full((len(seasons), 2, rows, cols), 0.8, dtype=np.float32)
        stack[:, :, :, : cols // 3] = 0.6
        records = [{"ano": s, "janela": "x", "cenas": []} for s in seasons]
        return SceneSet(stack, records, np.zeros((rows, cols, 3), np.uint8), "2026-01-15", "99XXX", 32723)

    monkeypatch.setattr(cli, "load_scenes", load_scenes)


def test_pipeline_writes_every_output(tmp_path, fake_scenes):
    stages = []
    run_pipeline(tmp_path / "out", parse_polygon(circle()), "Talhão teste", lambda *event: stages.append(event))
    # Scene reading is reported per season, so the slow part of the job shows progress.
    assert stages == [("buscar_imagens",), ("calcular_safras", (1, 3)), ("calcular_safras", (2, 3)),
                      ("calcular_safras", (3, 3)), ("calcular_safras",), ("persistencia",), ("pontos",)]
    for name in OUTPUTS:
        assert (tmp_path / "out" / name).is_file(), name
    summary = json.loads((tmp_path / "out" / "resumo.json").read_text(encoding="utf-8"))
    assert len(summary["zonas"]) == 2 and summary["talhao"]["nome"] == "Talhão teste"
    assert cli.load_scenes.__name__ == "load_scenes"  # CLI hooks restored


@pytest.mark.parametrize("exc,code", [(ConnectionError("down"), "satelite_indisponivel"),
                                      (OSError("HTTP 503"), "satelite_indisponivel"),
                                      (ValueError("Safra 2025: menos de duas cenas"), "dados_insuficientes")])
def test_pipeline_maps_satellite_failures(monkeypatch, tmp_path, exc, code):
    def load_scenes(*args, **kwargs):
        raise exc

    monkeypatch.setattr(cli, "load_scenes", load_scenes)
    with pytest.raises(JobError) as err:
        run_pipeline(tmp_path / "out", parse_polygon(circle()), None, lambda *event: None)
    assert err.value.code == code
    if code == "dados_insuficientes":
        assert "menos de duas cenas" in err.value.message
    assert cli.load_scenes is load_scenes
