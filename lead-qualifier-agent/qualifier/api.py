import json
import os
import re
from collections.abc import Callable
from datetime import datetime
from decimal import Decimal

import httpx
from fastapi import FastAPI, HTTPException, Request as HTTPRequest
from pydantic import BaseModel, Field
from starlette.responses import PlainTextResponse

from qualifier.core import INPUT_HANDOFF, Message, Result, conversation_step
from qualifier.limits import Limits, LimitsMiddleware


class OpenAIProvider:
    def reply(self, system: str, message: str) -> str:
        key = os.environ.get("LLM_API_KEY")
        if not key:
            raise ValueError("LLM_API_KEY is required")
        response = httpx.post(
            os.environ.get("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/") + "/chat/completions",
            headers={"Authorization": f"Bearer {key}"},
            json={"model": os.environ.get("LLM_MODEL", "gpt-4o-mini"), "messages": [
                {"role": "system", "content": system}, {"role": "user", "content": message}
            ]}, timeout=30,
        )
        response.raise_for_status()
        return str(response.json()["choices"][0]["message"]["content"])


class DemoProvider:
    def reply(self, system: str, message: str) -> str:
        fields, raw_text = message.split("\nMensagem do lead: ", 1)
        field = fields.removeprefix("Campos ausentes: ").split(", ")[0]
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
        elif field == "channel":
            channel = re.search(r"\b(whats\s?app|e-?mail|telefone)\b", text, re.IGNORECASE)
            if channel:
                value = {"whatsapp": "WhatsApp", "email": "E-mail", "telefone": "Telefone"}[channel[1].lower().replace(" ", "").replace("-", "")]
        return json.dumps({field: value} if value is not None else {}, ensure_ascii=False)


class Request(BaseModel):
    history: list[Message] = Field(default_factory=list, max_length=20)
    message: str = Field(min_length=1, max_length=1000)


def create_app(clock: Callable[[], datetime] | None = None) -> FastAPI:
    app = FastAPI()
    llm_enabled = os.environ.get("LLM_ENABLED", "false").lower() == "true"
    limits = Limits(clock)
    app.state.limits = limits
    app.add_middleware(LimitsMiddleware, limits=limits, llm_enabled=llm_enabled)

    @app.exception_handler(Exception)
    async def server_error(request: HTTPRequest, exc: Exception) -> PlainTextResponse:
        headers = {} if llm_enabled else {"X-Demo-Mode": "1"}
        return PlainTextResponse("Internal Server Error", status_code=500, headers=headers)

    @app.get("/healthz")
    def healthz() -> dict[str, str | bool]:
        return {"status": "ok", "llm_enabled": llm_enabled}

    @app.post("/qualify", response_model=Result)
    def qualify(request: Request) -> Result:
        try:
            provider = OpenAIProvider() if llm_enabled else DemoProvider()
            return conversation_step(request.history, request.message, provider)
        except (httpx.HTTPError, ValueError, KeyError, IndexError) as exc:
            raise HTTPException(status_code=502, detail="Qualifying provider unavailable") from exc

    return app


app = create_app()
