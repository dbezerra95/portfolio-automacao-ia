import json
import os
import re
import threading
from collections import Counter
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi import Request as HTTPRequest
from llm_budget import BudgetError, BudgetExceeded, Meter, meter_from_env
from pydantic import BaseModel, Field
from starlette.responses import JSONResponse, PlainTextResponse

from qualifier.agro import parse_area, parse_location
from qualifier.core import (
    INPUT_HANDOFF,
    PROFILES,
    Message,
    Result,
    conversation_step,
    get_profile,
    prompt_parts,
)
from qualifier.limits import Limits, LimitsMiddleware

# Every LLM call is metered in this llm-budget scope (cap per monthly cycle).
BUDGET_SCOPE = "demo-lead"
DEFAULT_BUDGET_USD = "10"
DEFAULT_MAX_OUTPUT_TOKENS = 200
BUDGET_EXHAUSTED = "A demonstração atingiu o teto mensal de gastos com IA. Volte no próximo ciclo."
BUDGET_UNAVAILABLE = "O controle de gastos com IA está indisponível; por segurança a demonstração está pausada."


def chat_meter() -> Meter:
    return meter_from_env(BUDGET_SCOPE, DEFAULT_BUDGET_USD, DEFAULT_MAX_OUTPUT_TOKENS)


class OpenAIProvider:
    """Chat completions through llm-budget: reserve before the request, settle the reported usage."""

    def __init__(self, meter: Meter | None = None) -> None:
        self.meter = meter or chat_meter()

    def reply(self, system: str, message: str) -> str:
        key = os.environ.get("LLM_API_KEY")
        if not key:
            raise ValueError("LLM_API_KEY is required")
        url = os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions"

        def send(max_tokens: int) -> dict:
            response = httpx.post(
                url,
                headers={"Authorization": f"Bearer {key}"},
                json={"model": os.environ.get("LLM_MODEL", "gpt-4o-mini"), "max_tokens": max_tokens,
                      "response_format": {"type": "json_object"}, "messages": [
                          {"role": "system", "content": system}, {"role": "user", "content": message}
                      ]}, timeout=30,
            )
            response.raise_for_status()
            return response.json()

        # The budget label is a fixed tag: lead text never reaches the budget store.
        body = self.meter.call(send, system, message, label="qualify")
        return str(body["choices"][0]["message"]["content"])


class Metrics:
    """Aggregate counters only, in memory. Lead text is never stored, logged or written."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._counts: Counter[str] = Counter()

    def add(self, name: str) -> None:
        with self._lock:
            self._counts[name] += 1

    def snapshot(self) -> dict[str, int]:
        names = ("requests", "qualified", "needs_handoff", "input_rejected", "budget_refused", "provider_error")
        with self._lock:
            return {name: self._counts[name] for name in names}


class DemoProvider:
    def reply(self, system: str, message: str) -> str:
        fields, raw_text = prompt_parts(message)
        field = fields[0]
        text = " ".join(raw_text.split()).strip(" .!?")
        value: str | None = None
        if field == "name":
            prefix = re.match(r"^(?:meu nome é|me chamo|sou [oa])\s+", text, re.IGNORECASE)
            name = text[prefix.end():] if prefix else text
            words = name.split()
            if (
                "?" not in raw_text
                and not any(re.search(pattern, raw_text, re.IGNORECASE) for pattern in INPUT_HANDOFF)
                and name.casefold() not in {"oi", "olá", "bom dia", "boa tarde", "boa noite"}
                and re.fullmatch(r"[^\W\d_]+(?:[ -][^\W\d_]+)*", name)
                and (prefix or (
                    2 <= len(words) <= 5
                    and words[0][0].isupper()
                    and all(word[0].isupper() or word in {"de", "da", "do", "dos", "das", "e"} for word in words)
                ))
            ):
                value = name
        elif field in {"company", "situation"}:
            value = text or None
        elif field == "debt_amount":
            amount = re.fullmatch(r"(?:R\$\s*)?(\d+(?:\.\d{3})*(?:,\d{1,2})?)\s*(mil)?", text, re.IGNORECASE)
            if amount:
                number = Decimal(amount[1].replace(".", "").replace(",", "."))
                value = format(number * (1000 if amount[2] else 1), "f").replace(".", ",")
        elif field == "area_ha":
            area = re.search(r"\d[\d.,]*(?:\s*mil\b)?(?:\s*(?:ha|hectares?)\b)?", text, re.IGNORECASE)
            if area and parse_area(area[0]) is not None:
                value = area[0]
        elif field == "location":
            place = re.search(r"([A-ZÀ-Ý][^\W\d_]*(?:\s+(?:d[aeo]s?\s+)?[A-ZÀ-Ý][^\W\d_]*)*)\s*(?:/|-|,)\s*([A-Za-z]{2})\b", text)
            if place and parse_location(f"{place[1]}/{place[2]}"):
                value = f"{place[1]}/{place[2]}"
        elif field in {"crop", "client_type", "need", "rural_credit", "urgency"}:
            # Agro choices: the schema maps keywords in the answer to a closed set of values.
            value = text or None
        elif field == "channel":
            channel = re.search(r"\b(whats\s?app|e-?mail|telefone)\b", text, re.IGNORECASE)
            if channel:
                value = {"whatsapp": "WhatsApp", "email": "E-mail", "telefone": "Telefone"}[channel[1].lower().replace(" ", "").replace("-", "")]
        return json.dumps({field: value} if value is not None else {}, ensure_ascii=False)


ProfileName = Literal["legal", "agro"]
assert set(ProfileName.__args__) == set(PROFILES)


class Request(BaseModel):
    history: list[Message] = Field(default_factory=list, max_length=20)
    message: str = Field(min_length=1, max_length=1000)
    # Lead schema; omitted -> LEAD_PROFILE from the environment ("legal" by default).
    profile: ProfileName | None = None


def create_app(clock: Callable[[], datetime] | None = None) -> FastAPI:
    app = FastAPI()
    llm_enabled = os.environ.get("LLM_ENABLED", "false").lower() == "true"
    default_profile = get_profile()  # fails fast on an unknown LEAD_PROFILE
    limits = Limits(clock)
    metrics = Metrics()
    app.state.limits = limits
    app.state.metrics = metrics
    app.add_middleware(LimitsMiddleware, limits=limits, llm_enabled=llm_enabled)

    @app.exception_handler(Exception)
    async def server_error(request: HTTPRequest, exc: Exception) -> PlainTextResponse:
        headers = {} if llm_enabled else {"X-Demo-Mode": "1"}
        return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)

    @app.get("/healthz")
    def healthz() -> dict[str, str | bool]:
        return {"status": "ok", "llm_enabled": llm_enabled}

    @app.get("/metrics")
    def metrics_endpoint() -> dict[str, int]:
        return metrics.snapshot()

    @app.exception_handler(BudgetError)
    async def budget_refused(request: HTTPRequest, exc: BudgetError) -> JSONResponse:
        # Fail closed: the budget refused or is unreachable, so the model was not called.
        message = BUDGET_EXHAUSTED if isinstance(exc, BudgetExceeded) else BUDGET_UNAVAILABLE
        headers = {} if llm_enabled else {"X-Demo-Mode": "1"}
        return JSONResponse({"detail": message}, status_code=503, headers=headers)

    @app.post("/qualify", response_model=Result)
    def qualify(request: Request) -> Result:
        metrics.add("requests")
        try:
            provider = OpenAIProvider() if llm_enabled else DemoProvider()
            profile = get_profile(request.profile) if request.profile else default_profile
            result = conversation_step(request.history, request.message, provider, profile)
        except BudgetError:
            metrics.add("budget_refused")
            raise
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            metrics.add("provider_error")
            raise HTTPException(status_code=502, detail="Qualifying provider unavailable") from exc
        for flag in ("qualified", "needs_handoff", "input_rejected"):
            if getattr(result, flag):
                metrics.add(flag)
        return result

    return app


app = create_app()
