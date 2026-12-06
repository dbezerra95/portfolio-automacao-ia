import asyncio
import json
import logging
import multiprocessing
import os
import secrets
import shutil
import tempfile
import time
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Callable

from fastapi import FastAPI, Request
from openpyxl import Workbook
from pydantic import BaseModel, Field, model_validator
from starlette.responses import JSONResponse

from rpa_legacy.limits import SAO_PAULO, LimitsMiddleware

log = logging.getLogger("rpa_legacy.demo")
DEFAULT_FOLHA = Path(__file__).resolve().parents[2] / "data" / "folha.xlsx"
Money = Annotated[Decimal, Field(ge=0, le=1_000_000, decimal_places=2, allow_inf_nan=False)]


class PayrollItem(BaseModel):
    participant_id: str = Field(pattern=r"^P[0-9]{3}$")
    valor: Money


class ReconcileRequest(BaseModel):
    competencia: str = Field(pattern=r"^[0-9]{4}-(0[1-9]|1[0-2])$")
    folha: list[PayrollItem] | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def unique_participants(self) -> "ReconcileRequest":
        ids = [item.participant_id for item in self.folha or []]
        if len(ids) != len(set(ids)):
            raise ValueError("participant_id duplicado na folha")
        return self


class JobTimeout(Exception):
    pass


class JobFailed(Exception):
    pass


def _money(value: Decimal | None) -> str | None:
    return None if value is None else str(value.quantize(Decimal("0.01")))


def reconcile_job(workdir: str, competencia: str, folha: list[tuple[str, str]] | None, username: str, password: str) -> dict[str, Any]:
    """Run the real robot against the local fictitious system; everything lives in a temporary directory."""
    os.environ["LEGACY_USER"], os.environ["LEGACY_PASSWORD"] = username, password
    os.environ.setdefault("LEGACY_SECRET", secrets.token_hex(32))
    from rpa_legacy.reconcile import load_results, reconcile_summary
    from rpa_legacy.robot import collect
    from rpa_legacy.server import local_legacy_server

    out = Path(workdir)
    payroll = DEFAULT_FOLHA
    if folha is not None:
        payroll = out / "folha.xlsx"
        book = Workbook()
        book.active.append(["participant_id", "competencia", "valor"])
        for participant, value in folha:
            book.active.append([participant, competencia, float(Decimal(value))])
        book.save(payroll)
    with local_legacy_server() as url:
        export = collect(url, username, password, competencia, out / "robot")
    results = load_results(export, payroll, competencia, Decimal(os.getenv("RPA_TOLERANCE", "0.01")))
    audit = (out / "robot" / "audit.jsonl").read_text(encoding="utf-8").splitlines()
    steps = [{k: row[k] for k in ("step", "outcome", "duration")} for row in map(json.loads, audit)]
    return {
        "resumo": reconcile_summary(results),
        "linhas": [{"participante": p, "competencia": m, "situacao": s, "sistema": _money(a), "folha": _money(b)} for p, m, s, a, b in results],
        "passos": steps,
    }


def _child(conn: Any, workdir: str, target: Callable[..., Any], args: tuple[Any, ...]) -> None:
    os.setsid()  # own process group, so the parent can kill Chromium together with the job
    os.environ["TMPDIR"] = workdir  # Chromium profile and temp files stay inside workdir
    tempfile.tempdir = None
    try:
        conn.send(("ok", target(workdir, *args)))
    except BaseException as exc:
        conn.send(("error", type(exc).__name__))
    finally:
        conn.close()


def run_in_child(target: Callable[..., Any], args: tuple[Any, ...], timeout: float) -> Any:
    """Run target(workdir, *args) in a child process; kill its whole process group if it exceeds timeout.

    workdir is created here and always removed here, even when the child is killed."""
    workdir = tempfile.mkdtemp(prefix="rpa-demo-")
    ctx = multiprocessing.get_context("spawn")
    receiver, sender = ctx.Pipe(duplex=False)
    proc = ctx.Process(target=_child, args=(sender, workdir, target, args), daemon=True)
    proc.start()
    sender.close()
    try:
        if not receiver.poll(timeout):
            raise JobTimeout
        try:
            status, payload = receiver.recv()
        except EOFError:
            raise JobFailed("child exited without result") from None
        if status != "ok":
            raise JobFailed(payload)
        return payload
    finally:
        try:
            os.killpg(proc.pid, 9)
        except (ProcessLookupError, PermissionError):
            pass
        proc.kill()
        proc.join()
        receiver.close()
        shutil.rmtree(workdir, ignore_errors=True)


def default_runner(competencia: str, folha: list[tuple[str, str]] | None) -> dict[str, Any]:
    username, password = os.environ.get("LEGACY_USER"), os.environ.get("LEGACY_PASSWORD")
    if not username or not password:
        raise RuntimeError("LEGACY_USER and LEGACY_PASSWORD must be set")
    return run_in_child(reconcile_job, (competencia, folha, username, password), float(os.environ.get("JOB_TIMEOUT_S", "45")))


def create_app(clock: Callable[[], datetime] = lambda: datetime.now(SAO_PAULO),
               monotonic: Callable[[], float] = time.monotonic,
               runner: Callable[[str, list[tuple[str, str]] | None], dict[str, Any]] = default_runner) -> FastAPI:
    queue_max = int(os.environ.get("QUEUE_MAX", "2"))
    job_timeout = float(os.environ.get("JOB_TIMEOUT_S", "45"))
    request_timeout = float(os.environ.get("REQUEST_TIMEOUT_S", "150"))
    if request_timeout <= (1 + queue_max) * job_timeout:
        raise RuntimeError("REQUEST_TIMEOUT_S must be greater than (1 + QUEUE_MAX) * JOB_TIMEOUT_S")
    app = FastAPI(title="Conciliação RPA (demo)")
    app.add_middleware(LimitsMiddleware, clock=clock, monotonic=monotonic)
    lock = asyncio.Lock()
    pending = 0  # running + waiting; slot is freed only when the job really ended

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500, headers={"X-Demo-Mode": "1"})

    @app.get("/healthz")
    def healthz() -> dict[str, str]:
        return {"status": "ok"}

    @app.post("/reconcile")
    async def reconcile_endpoint(request: ReconcileRequest) -> JSONResponse:
        nonlocal pending
        if pending >= 1 + queue_max:
            return JSONResponse({"detail": "Demonstração ocupada. Tente novamente em alguns segundos."},
                                status_code=503, headers={"Retry-After": "15"})
        pending += 1
        started = False
        folha = None if request.folha is None else [(i.participant_id, str(i.valor)) for i in request.folha]

        async def job() -> dict[str, Any]:
            nonlocal pending, started
            try:
                async with lock:
                    started = True
                    return await asyncio.to_thread(runner, request.competencia, folha)
            finally:
                pending -= 1

        task = asyncio.create_task(job())
        begin = time.monotonic()
        try:
            result = await asyncio.shield(task)
        except asyncio.CancelledError:
            if not started:
                task.cancel()
            task.add_done_callback(lambda t: t.cancelled() or t.exception())
            raise
        except JobTimeout:
            log.info("job timeout competencia=%s", request.competencia)
            return JSONResponse({"detail": "A execução do robô passou do tempo limite. Tente novamente."}, status_code=504)
        except JobFailed as exc:
            log.info("job failed reason=%s", exc)
            return JSONResponse({"detail": "O robô falhou ao executar a conciliação."}, status_code=502)
        duration = round(time.monotonic() - begin, 3)
        log.info("job ok competencia=%s steps=%s resumo=%s duration=%s", request.competencia, [(s["step"], s["outcome"]) for s in result["passos"]], result["resumo"], duration)
        return JSONResponse({"competencia": request.competencia, **result, "duracao": duration})

    return app


app = create_app()
