"""Public web demo: management zones for a drawn pivot, with precomputed real examples.

One serial worker runs the soil-zones CLI in a child process (killed on timeout). Anti-abuse: area cap
checked before any network call, one job per IP per hour (cache hits are free), cache by the hash of the
normalized polygon, bounded queue, bounded request body, no upload. Start with
``uvicorn soil_zones.demo_api:create_app --factory``.
"""
import asyncio
import contextlib
import hashlib
import io
import json
import logging
import math
import multiprocessing
import os
import re
import secrets
import shutil
import sys
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import shapely
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from shapely.geometry import Polygon, shape
from starlette.responses import FileResponse, HTMLResponse, JSONResponse, Response

from .cli import polygon_area_ha

log = logging.getLogger("soil_zones.demo")
PACKAGE_ROOT = Path(__file__).resolve().parents[2]
STAGES = ("buscar_imagens", "calcular_safras", "persistencia", "pontos")
# Served name -> (key in Result.arquivos, media type, inline?)
FILES = {
    "guia-amostragem.pdf": ("pdf", "application/pdf", True),
    "zonas.geojson": ("geojson", "application/geo+json", False),
    "zonas_pontos.kml": ("kml", "application/vnd.google-earth.kml+xml", False),
    "shapefile.zip": ("shp", "application/zip", False),
    "zonas.png": ("zonas_png", "image/png", True),
    "ndvi_relativo.png": ("ndvi_png", "image/png", True),
}
ID_RE = re.compile(r"^[a-z0-9-]{1,40}$")
MESSAGES = {
    "satelite_indisponivel": "Não foi possível acessar as imagens de satélite agora. Tente mais tarde ou veja os exemplos.",
    "tempo_esgotado": "O processamento passou do tempo limite. Tente uma área menor ou veja os exemplos.",
    "dados_insuficientes": "Imagens insuficientes para esta área",
    "falha_processamento": "Não foi possível processar esta área.",
}


class JobError(Exception):
    def __init__(self, code: str, message: str | None = None) -> None:
        super().__init__(code)
        self.code, self.message = code, message or MESSAGES.get(code, MESSAGES["falha_processamento"])


class InvalidPolygon(ValueError):
    pass


def env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, default))


# ---------------------------------------------------------------- polygon


def parse_polygon(payload: Any, max_vertices: int = 500) -> dict:
    """GeoJSON Polygon (or a Feature holding one) -> validated, normalized Polygon geometry (6 decimals)."""
    if isinstance(payload, dict) and payload.get("type") == "Feature":
        payload = payload.get("geometry")
    if not isinstance(payload, dict) or payload.get("type") != "Polygon":
        raise InvalidPolygon("Envie um polígono GeoJSON (Polygon ou Feature com Polygon).")
    rings = payload.get("coordinates")
    if not isinstance(rings, list) or not rings:
        raise InvalidPolygon("Polígono sem coordenadas.")
    if sum(len(r) if isinstance(r, list) else 0 for r in rings) > max_vertices:
        raise InvalidPolygon(f"Polígono com mais de {max_vertices} vértices.")
    clean = []
    for ring in rings:
        if not isinstance(ring, list):
            raise InvalidPolygon("Anel do polígono inválido.")
        points = []
        for point in ring:
            if (not isinstance(point, list) or len(point) < 2
                    or not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in point[:2])):
                raise InvalidPolygon("Coordenada inválida; use [longitude, latitude].")
            lon, lat = float(point[0]), float(point[1])
            if not (math.isfinite(lon) and math.isfinite(lat) and -180 <= lon <= 180 and -90 <= lat <= 90):
                raise InvalidPolygon("Coordenada fora do intervalo de longitude/latitude.")
            points.append((round(lon, 6), round(lat, 6)))
        if points and points[0] != points[-1]:
            points.append(points[0])
        if len(set(points)) < 3:
            raise InvalidPolygon("O polígono precisa de ao menos 3 vértices distintos.")
        clean.append(points)
    polygon = Polygon(clean[0], clean[1:])
    if not polygon.is_valid:
        raise InvalidPolygon("Polígono com autointerseção ou anéis inválidos.")
    normalized = shapely.normalize(polygon)
    return {"type": "Polygon", "coordinates": [[list(p) for p in normalized.exterior.coords]]
            + [[list(p) for p in interior.coords] for interior in normalized.interiors]}


def polygon_hash(geometry: dict) -> str:
    return hashlib.sha256(json.dumps(geometry["coordinates"], separators=(",", ":")).encode()).hexdigest()[:24]


# ---------------------------------------------------------------- pipeline (runs in the child process)


def run_pipeline(workdir: Path, geometry: dict, name: str | None, on_stage: Callable[..., None]) -> None:
    """Run the soil-zones CLI on `geometry`, writing every output (PDF included) into `workdir`.

    Stages are reported by wrapping the CLI's own steps; failures become JobError with a pt-BR message.
    The Planetary Computer boundary is `cli.load_scenes`: a ValueError there means the imagery exists
    but is not enough (clouds, tile coverage); anything else means the service is unreachable.
    """
    from . import cli

    workdir.mkdir(parents=True, exist_ok=True)
    field_path = workdir / "field.geojson"
    field_path.write_text(json.dumps({"type": "Feature", "properties": {}, "geometry": geometry}), encoding="utf-8")
    failure: list[JobError] = []
    originals = {n: getattr(cli, n) for n in ("load_scenes", "seasonal_relative_ndvi", "classify", "sampling_points")}

    def staged(stage: str, func: Callable[..., Any]) -> Callable[..., Any]:
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            on_stage(stage)
            if stage == "buscar_imagens":
                # Reading each season's scenes is the slow part: report it as per-season progress.
                kwargs["on_progress"] = lambda current, total: on_stage("calcular_safras", (current, total))
            try:
                return func(*args, **kwargs)
            except ValueError as exc:
                if stage == "buscar_imagens":
                    failure.append(JobError("dados_insuficientes", f"{MESSAGES['dados_insuficientes']}: {exc}."))
                raise
            except Exception as exc:
                if stage == "buscar_imagens":
                    log.warning("planetary computer failure: %s", type(exc).__name__)
                    failure.append(JobError("satelite_indisponivel"))
                raise
        return wrapper

    for stage, attr in zip(STAGES, originals):
        setattr(cli, attr, staged(stage, originals[attr]))
    argv = ["soil-zones", "--field", str(field_path), "--seasons", "3", "--k", "3", "--pdf", "--out", str(workdir)]
    if name:
        argv += ["--field-name", name]
    stderr = io.StringIO()
    saved_argv = sys.argv
    sys.argv = argv
    try:
        with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(io.StringIO()):
            cli.main()
    except SystemExit as exc:
        if exc.code:
            if failure:
                raise failure[0] from None
            detail = stderr.getvalue().strip().splitlines()[-1:] or [""]
            log.info("cli exit=%s %s", exc.code, detail[0][:200])
            raise JobError("falha_processamento") from None
    finally:
        sys.argv = saved_argv
        for attr, func in originals.items():
            setattr(cli, attr, func)


def _child(conn: Any, workdir: str, geometry: dict, name: str | None) -> None:
    os.setsid()  # own process group, so the parent can kill everything on timeout
    try:
        run_pipeline(Path(workdir), geometry, name,
                     lambda stage, progress=None: conn.send(("stage", stage, progress)))
        conn.send(("ok", None, None))
    except JobError as exc:
        conn.send(("error", exc.code, exc.message))
    except BaseException as exc:  # noqa: BLE001 - child boundary: report and exit
        conn.send(("error", "falha_processamento", type(exc).__name__))
    finally:
        conn.close()


def run_in_child(workdir: Path, geometry: dict, name: str | None, on_stage: Callable[..., None],
                 timeout: float, target: Callable[..., None] = _child) -> None:
    """Run target in a spawned child; kill its process group when it exceeds `timeout` seconds."""
    ctx = multiprocessing.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=target, args=(sender, str(workdir), geometry, name), daemon=True)
    proc.start()
    sender.close()
    deadline = time.monotonic() + timeout
    try:
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0 or not receiver.poll(remaining):
                raise JobError("tempo_esgotado")
            try:
                message = receiver.recv()
            except EOFError:
                raise JobError("falha_processamento") from None
            if message[0] == "stage":
                progress = message[2] if len(message) > 2 else None
                if progress is None:
                    on_stage(message[1])
                else:
                    on_stage(message[1], tuple(progress))
                continue
            if message[0] == "error":
                raise JobError(message[1], message[2] if message[1] != "falha_processamento" else None)
            return
    finally:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(proc.pid, 9)
        proc.kill()
        proc.join()
        receiver.close()


Runner = Callable[[Path, dict, "str | None", Callable[[str], None]], None]


def default_runner(workdir: Path, geometry: dict, name: str | None, on_stage: Callable[..., None]) -> None:
    run_in_child(workdir, geometry, name, on_stage, env_float("JOB_TIMEOUT_S", 240))


# ---------------------------------------------------------------- results


def build_result(result_id: str, folder: Path, url_prefix: str) -> dict:
    def load(name: str) -> dict:
        path = folder / name
        if not path.exists():
            return {"type": "FeatureCollection", "features": []}
        return json.loads(path.read_text(encoding="utf-8"))

    return {"id": result_id, "resumo": load("resumo.json"), "zonas": load("zonas.geojson"),
            "pontos": load("pontos_coleta.geojson"),
            "arquivos": {key: f"{url_prefix}/{name}" for name, (key, _, _) in FILES.items()}}


def load_examples(folder: Path) -> dict[str, dict]:
    """examples/exemplos.json lists the example ids in display order; each id has its CLI output folder."""
    index = folder / "exemplos.json"
    if not index.exists():
        return {}
    examples = {}
    for entry in json.loads(index.read_text(encoding="utf-8")):
        path = folder / entry["id"]
        summary = json.loads((path / "resumo.json").read_text(encoding="utf-8"))
        field_geo = json.loads((path / "field.geojson").read_text(encoding="utf-8"))
        feature = field_geo["features"][0] if field_geo.get("type") == "FeatureCollection" else field_geo
        center = summary.get("centro_pivo")
        if center:
            centro = [center["lon"], center["lat"]]
        else:
            c = shape(feature["geometry"]).centroid
            centro = [round(c.x, 6), round(c.y, 6)]
        examples[entry["id"]] = {
            "id": entry["id"], "nome": entry["nome"], "rotulo": "real", "area_ha": summary["area_poligono_ha"],
            "zonas": len(summary["zonas"]), "pontos": summary["pontos_coleta"], "centro": centro,
            "poligono": {"type": "Feature", "properties": {"nome": entry["nome"]}, "geometry": feature["geometry"]},
        }
    return examples


# ---------------------------------------------------------------- app


@dataclass
class Job:
    id: str
    key: str
    ip: str
    geometry: dict
    name: str | None
    status: str = "queued"
    etapa: str | None = None
    progresso: tuple[int, int] | None = None
    erro: dict | None = None
    created: float = 0.0
    started: float | None = None
    finished: float | None = None
    counted: bool = True


def error(status: int, code: str, **extra: Any) -> JSONResponse:
    headers = {"Retry-After": str(extra["retry_after_s"])} if "retry_after_s" in extra else None
    return JSONResponse({"erro": code, **extra}, status_code=status, headers=headers)


def client_ip(request: Request, trusted_proxy: bool) -> str:
    ip = request.client.host if request.client else "unknown"
    forwarded = request.headers.get("x-forwarded-for")
    if trusted_proxy and forwarded:
        ip = forwarded.split(",")[-1].strip() or ip  # last hop is the address Caddy saw
    return ip


def create_app(runner: Runner = default_runner, monotonic: Callable[[], float] = time.monotonic) -> FastAPI:
    trusted_proxy = os.environ.get("TRUSTED_PROXY") == "1"
    max_area = env_float("MAX_AREA_HA", 200)
    min_area = env_float("MIN_AREA_HA", 1)
    max_body = int(env_float("MAX_BODY_BYTES", 32768))
    max_vertices = int(env_float("MAX_VERTICES", 500))
    queue_max = int(env_float("QUEUE_MAX", 3))
    per_hour = int(env_float("IP_JOBS_PER_HOUR", 3))
    cooldown = env_float("SATELLITE_COOLDOWN_S", 300)
    results_max = int(env_float("RESULTS_MAX", 50))
    results_dir = Path(os.environ.get("RESULTS_DIR", "/tmp/soil-demo")) / "jobs"
    examples_dir = Path(os.environ.get("EXAMPLES_DIR", PACKAGE_ROOT / "examples"))
    web_dir = Path(os.environ.get("WEB_DIR", PACKAGE_ROOT / "demo_web"))
    examples = load_examples(examples_dir)

    jobs: dict[str, Job] = {}
    by_key: dict[str, str] = {}
    waiting: deque[Job] = deque()
    ip_hits: dict[str, deque[float]] = {}
    state = {"running": None, "durations": deque([env_float("JOB_ETA_S", 90)], maxlen=10), "satellite_down": None}
    wake = asyncio.Event()

    def avg_duration() -> float:
        return sum(state["durations"]) / len(state["durations"])

    def position(job: Job) -> int:
        return list(waiting).index(job) + 1 if job in waiting else 0

    def eta(job: Job) -> int:
        avg = avg_duration()
        running: Job | None = state["running"]
        if job.status == "running":
            return max(5, round(avg - (monotonic() - (job.started or monotonic()))))
        if job.status != "queued":
            return 0
        ahead = position(job) - 1
        current = max(5.0, avg - (monotonic() - (running.started or monotonic()))) if running else 0.0
        return round(current + ahead * avg + avg)

    def job_dir(job: Job) -> Path:
        return results_dir / job.id

    def evict() -> None:
        finished = sorted((j for j in jobs.values() if j.status in ("done", "failed")), key=lambda j: j.finished or 0)
        for old in finished[: max(0, len(finished) - results_max)]:
            jobs.pop(old.id, None)
            if by_key.get(old.key) == old.id:
                by_key.pop(old.key, None)
            shutil.rmtree(job_dir(old), ignore_errors=True)

    async def worker() -> None:
        while True:
            while not waiting:
                wake.clear()
                await wake.wait()
            job = waiting.popleft()
            state["running"] = job
            job.status, job.started = "running", monotonic()

            def on_stage(stage: str, progress: tuple[int, int] | None = None, job: Job = job) -> None:
                job.etapa, job.progresso = stage, (tuple(progress) if progress else None)

            try:
                await asyncio.to_thread(runner, job_dir(job), job.geometry, job.name, on_stage)
                job.status = "done"
                state["durations"].append(monotonic() - job.started)
                state["satellite_down"] = None
            except Exception as exc:  # noqa: BLE001 - every failure becomes a failed job, never a crash
                err = exc if isinstance(exc, JobError) else JobError("falha_processamento")
                job.status, job.erro = "failed", {"codigo": err.code, "mensagem": err.message}
                by_key.pop(job.key, None)
                shutil.rmtree(job_dir(job), ignore_errors=True)
                if err.code in ("satelite_indisponivel", "tempo_esgotado"):
                    # Not the visitor's fault: give the hourly slot back.
                    hits = ip_hits.get(job.ip)
                    if job.counted and hits and job.created in hits:
                        hits.remove(job.created)
                if err.code == "satelite_indisponivel":
                    state["satellite_down"] = monotonic()
                log.info("job %s failed: %s", job.id, err.code)
            finally:
                job.finished, job.etapa = monotonic(), None if job.status == "done" else job.etapa
                state["running"] = None
                evict()

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        task = asyncio.create_task(worker())
        try:
            yield
        finally:
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app = FastAPI(title="Zonas de manejo (demo)", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)

    @app.middleware("http")
    async def headers(request: Request, call_next: Callable[[Request], Any]) -> Response:
        response = await call_next(request)
        response.headers["X-Demo-Mode"] = "1"
        response.headers["X-Content-Type-Options"] = "nosniff"
        return response

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        log.exception("unhandled error")
        return JSONResponse({"erro": "erro_interno"}, status_code=500)

    @app.get("/healthz")
    def healthz() -> dict[str, bool]:
        return {"ok": True}

    @app.get("/api/examples")
    def list_examples() -> list[dict]:
        return list(examples.values())

    @app.get("/api/examples/{example_id}")
    def get_example(example_id: str) -> JSONResponse:
        if example_id not in examples:
            return error(404, "exemplo_nao_encontrado")
        return JSONResponse(build_result(example_id, examples_dir / example_id, f"/api/files/examples/{example_id}"))

    @app.post("/api/jobs")
    async def create_job(request: Request) -> JSONResponse:
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > max_body:
                return error(400, "poligono_invalido", detalhe=f"Requisição acima de {max_body} bytes.")
        try:
            payload = json.loads(body)
        except (ValueError, UnicodeDecodeError):
            return error(400, "poligono_invalido", detalhe="Corpo não é JSON válido.")
        if not isinstance(payload, dict):
            return error(400, "poligono_invalido", detalhe="Envie {\"poligono\": ...}.")
        name = payload.get("nome_talhao")
        if name is not None:
            if not isinstance(name, str):
                return error(400, "poligono_invalido", detalhe="nome_talhao deve ser texto.")
            name = " ".join("".join(ch for ch in name if ch.isprintable()).split())[:60] or None
        try:
            geometry = parse_polygon(payload.get("poligono"), max_vertices)
        except InvalidPolygon as exc:
            return error(400, "poligono_invalido", detalhe=str(exc))
        area = polygon_area_ha(geometry)
        if area > max_area:
            return error(400, "area_acima_limite", area_ha=round(area, 1), limite_ha=round(max_area))
        if area < min_area:
            return error(400, "poligono_invalido", detalhe=f"Área de {area:.2f} ha; o mínimo é {min_area:g} ha.")
        key = polygon_hash(geometry)
        existing = jobs.get(by_key.get(key, ""))
        if existing and existing.status == "done":
            return JSONResponse({"job_id": existing.id, "cache": True})
        if existing:  # same polygon already queued or running: share it, free of charge
            return JSONResponse({"job_id": existing.id, "posicao": max(1, position(existing))}, status_code=202)
        now = monotonic()
        down = state["satellite_down"]
        if down is not None and now - down < cooldown:
            return error(503, "satelite_indisponivel")
        ip = client_ip(request, trusted_proxy)
        hits = ip_hits.setdefault(ip, deque())
        while hits and hits[0] <= now - 3600:
            hits.popleft()
        if len(hits) >= per_hour:
            return error(429, "limite_por_hora", retry_after_s=max(1, math.ceil(hits[0] + 3600 - now)))
        if len(waiting) >= queue_max:
            return error(503, "fila_cheia")
        hits.append(now)
        job = Job(id=secrets.token_hex(8), key=key, ip=ip, geometry=geometry, name=name, created=now)
        jobs[job.id], by_key[key] = job, job.id
        waiting.append(job)
        wake.set()
        log.info("job %s queued area=%.1f ha", job.id, area)
        return JSONResponse({"job_id": job.id, "posicao": position(job)}, status_code=202)

    @app.get("/api/jobs/{job_id}")
    def get_job(job_id: str) -> JSONResponse:
        job = jobs.get(job_id)
        if job is None:
            return error(404, "job_nao_encontrado")
        body: dict[str, Any] = {"status": job.status, "posicao": position(job), "etapa": job.etapa, "eta_s": eta(job),
                                "progresso": ({"atual": job.progresso[0], "total": job.progresso[1]}
                                              if job.progresso and job.status == "running" else None)}
        if job.status == "done":
            body["resultado"] = build_result(job.id, job_dir(job), f"/api/files/jobs/{job.id}")
        if job.erro:
            body["erro"] = job.erro
        return JSONResponse(body)

    @app.get("/api/files/{kind}/{item_id}/{name}")
    def get_file(kind: str, item_id: str, name: str) -> Response:
        if name not in FILES or not ID_RE.match(item_id):
            return error(404, "arquivo_nao_encontrado")
        if kind == "examples" and item_id in examples:
            path = examples_dir / item_id / name
        elif kind == "jobs" and item_id in jobs and jobs[item_id].status == "done":
            path = job_dir(jobs[item_id]) / name
        else:
            return error(404, "arquivo_nao_encontrado")
        if not path.is_file():
            return error(404, "arquivo_nao_encontrado")
        _, media, inline = FILES[name]
        return FileResponse(path, media_type=media, filename=name,
                            content_disposition_type="inline" if inline else "attachment")

    if (web_dir / "index.html").is_file():
        app.mount("/", StaticFiles(directory=web_dir, html=True), name="web")
    else:
        @app.get("/")
        def placeholder() -> HTMLResponse:
            return HTMLResponse("<!doctype html><meta charset=utf-8><title>Zonas de manejo</title>"
                                "<p>Demo em preparação. Exemplos em <a href=/api/examples>/api/examples</a>.</p>")

    return app
