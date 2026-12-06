import asyncio
import math
import os
from collections import deque
from collections.abc import Callable
from datetime import datetime
from zoneinfo import ZoneInfo

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class Limits:
    def __init__(self, clock: Callable[[], datetime] | None = None) -> None:
        self.clock = clock or (lambda: datetime.now(ZoneInfo("America/Sao_Paulo")))
        self.rate = int(os.environ.get("RATE_PER_MIN", "20"))
        self.daily_cap = int(os.environ.get("DAILY_CAP", "500"))
        self.max_body = int(os.environ.get("MAX_BODY_BYTES", "32768"))
        self.timeout = float(os.environ.get("REQUEST_TIMEOUT_S", "20"))
        self.trusted_proxy = os.environ.get("TRUSTED_PROXY") == "1"
        self.reset()

    def reset(self) -> None:
        self.requests: dict[str, deque[float]] = {}
        self.day = None
        self.daily_count = 0

    def check(self, scope: Scope) -> JSONResponse | None:
        now = self.clock().astimezone(ZoneInfo("America/Sao_Paulo"))
        if self.day != now.date():
            self.day = now.date()
            self.daily_count = 0
        timestamp = now.timestamp()
        for ip, requests in list(self.requests.items()):
            while requests and requests[0] <= timestamp - 60:
                requests.popleft()
            if not requests:
                del self.requests[ip]
        ip = scope["client"][0] if scope.get("client") else "unknown"
        forwarded = Headers(scope=scope).get("x-forwarded-for")
        if self.trusted_proxy and forwarded:
            ip = forwarded.split(",")[-1].strip()
        requests = self.requests.setdefault(ip, deque())
        if len(requests) >= self.rate:
            retry_after = max(1, math.ceil(requests[0] + 60 - timestamp))
            return JSONResponse(
                {"detail": "Muitas requisições. Tente de novo em instantes."},
                status_code=429, headers={"Retry-After": str(retry_after)},
            )
        if self.daily_count >= self.daily_cap:
            return JSONResponse(
                {"detail": "A demonstração atingiu o limite de hoje. Volte amanhã."},
                status_code=503,
            )
        requests.append(timestamp)
        self.daily_count += 1
        return None


class LimitsMiddleware:
    def __init__(self, app: ASGIApp, limits: Limits, llm_enabled: bool) -> None:
        self.app = app
        self.limits = limits
        self.llm_enabled = llm_enabled

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_response(message: Message) -> None:
            if message["type"] == "http.response.start" and not self.llm_enabled:
                MutableHeaders(scope=message)["X-Demo-Mode"] = "1"
            await send(message)

        if scope["method"] == "GET" and scope["path"] == "/healthz":
            await self.app(scope, receive, send_response)
            return
        rejection = self.limits.check(scope)
        if rejection is not None:
            await rejection(scope, receive, send_response)
            return
        try:
            await asyncio.wait_for(self.dispatch(scope, receive, send_response), self.limits.timeout)
        except TimeoutError:
            await JSONResponse(
                {"detail": "A demonstração demorou demais. Tente novamente em instantes."},
                status_code=504,
            )(scope, receive, send_response)

    async def dispatch(self, scope: Scope, receive: Receive, send: Send) -> None:
        content_length = Headers(scope=scope).get("content-length")
        try:
            declared_size = int(content_length) if content_length else 0
            if declared_size < 0:
                raise ValueError("Negative Content-Length")
        except ValueError:
            await JSONResponse({"detail": "Content-Length inválido."}, status_code=400)(scope, receive, send)
            return
        if declared_size > self.limits.max_body:
            await JSONResponse({"detail": "Corpo da requisição muito grande."}, status_code=413)(scope, receive, send)
            return
        body = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(body) + len(chunk) > self.limits.max_body:
                await JSONResponse({"detail": "Corpo da requisição muito grande."}, status_code=413)(scope, receive, send)
                return
            body.extend(chunk)
            if not message.get("more_body", False):
                break

        async def receive_body() -> Message:
            return {"type": "http.request", "body": bytes(body), "more_body": False}

        await self.app(scope, receive_body, send)
