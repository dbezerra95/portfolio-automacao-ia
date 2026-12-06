import os
import time
from datetime import datetime
from typing import Callable

from fastapi import FastAPI, Request
from llm_budget import BudgetError
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse

from rag_normativos.core import Answer, DemoProvider, OpenAICompatible, ask, budget_message, load_index
from rag_normativos.limits import SAO_PAULO, LimitsMiddleware


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)


def create_app(clock: Callable[[], datetime] = lambda: datetime.now(SAO_PAULO),
               monotonic: Callable[[], float] = time.monotonic) -> FastAPI:
    llm_enabled = os.environ.get("LLM_ENABLED", "false").lower() == "true"
    index = load_index()
    provider = OpenAICompatible() if llm_enabled else DemoProvider()
    app = FastAPI(title="RAG de normativos")
    app.add_middleware(LimitsMiddleware, llm_enabled=llm_enabled, clock=clock, monotonic=monotonic)

    @app.exception_handler(Exception)
    async def internal_error(request: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500,
                            headers={"X-Demo-Mode": "1"} if not llm_enabled else {})

    @app.exception_handler(BudgetError)
    async def budget_refused(request: Request, exc: BudgetError) -> JSONResponse:
        # Fail closed: the budget refused or is unreachable, so the model was not called.
        return JSONResponse({"detail": budget_message(exc)}, status_code=503)

    @app.get("/healthz")
    def healthz() -> dict[str, str | bool]:
        return {"status": "ok", "llm_enabled": llm_enabled}

    @app.post("/ask", response_model=Answer)
    def ask_endpoint(request: Question) -> Answer:
        return ask(request.question, index, provider)

    return app


app = create_app()
