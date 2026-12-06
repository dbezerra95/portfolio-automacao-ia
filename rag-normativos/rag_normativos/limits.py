import asyncio
import math
import os
import time
from collections import deque
from datetime import datetime
from typing import Callable
from zoneinfo import ZoneInfo

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

SAO_PAULO = ZoneInfo("America/Sao_Paulo")


class LimitsMiddleware:
    def __init__(self, app: ASGIApp, llm_enabled: bool,
                 clock: Callable[[], datetime] = lambda: datetime.now(SAO_PAULO),
                 monotonic: Callable[[], float] = time.monotonic) -> None:
        self.app, self.llm_enabled = app, llm_enabled
        self.clock, self.monotonic = clock, monotonic
        self.rate = int(os.environ.get("RATE_PER_MIN", "20"))
        self.cap = int(os.environ.get("DAILY_CAP", "500"))
        self.max_body = int(os.environ.get("MAX_BODY_BYTES", "8192"))
        self.timeout = float(os.environ.get("REQUEST_TIMEOUT_S", "20"))
        self.trusted_proxy = os.environ.get("TRUSTED_PROXY") == "1"
        self.requests: dict[str, deque[float]] = {}
        self.day = self.clock().astimezone(SAO_PAULO).date()
        self.daily_count = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_mode(message: Message) -> None:
            if message["type"] == "http.response.start" and not self.llm_enabled:
                MutableHeaders(scope=message)["X-Demo-Mode"] = "1"
            await send(message)

        if scope["method"] == "GET" and scope["path"] == "/healthz":
            await self.app(scope, receive, send_with_mode)
            return

        headers = Headers(scope=scope)
        ip = scope["client"][0] if scope.get("client") else "unknown"
        if self.trusted_proxy and headers.get("x-forwarded-for"):
            ip = headers["x-forwarded-for"].split(",")[-1].strip()
        now = self.monotonic()
        for client in list(self.requests):
            times = self.requests[client]
            while times and times[0] <= now - 60:
                times.popleft()
            if not times:
                del self.requests[client]
        times = self.requests.setdefault(ip, deque())
        if len(times) >= self.rate:
            retry = max(1, math.ceil(60 - (now - times[0])))
            await JSONResponse({"detail": "Muitas requisições. Tente de novo em instantes."},
                               status_code=429, headers={"Retry-After": str(retry)})(scope, receive, send_with_mode)
            return
        day = self.clock().astimezone(SAO_PAULO).date()
        if day != self.day:
            self.day, self.daily_count = day, 0
        if self.daily_count >= self.cap:
            await JSONResponse({"detail": "A demonstração atingiu o limite de hoje. Volte amanhã."},
                               status_code=503)(scope, receive, send_with_mode)
            return
        times.append(now)
        self.daily_count += 1

        async def process() -> None:
            try:
                content_length = int(headers.get("content-length", "0"))
                if content_length < 0:
                    raise ValueError
            except ValueError:
                await JSONResponse({"detail": "Content-Length inválido."}, status_code=400)(
                    scope, receive, send_with_mode)
                return
            if content_length > self.max_body:
                await JSONResponse({"detail": "Corpo da requisição muito grande."}, status_code=413)(
                    scope, receive, send_with_mode)
                return
            body = bytearray()
            while True:
                message = await receive()
                if message["type"] == "http.disconnect":
                    return
                chunk = message.get("body", b"")
                if len(body) + len(chunk) > self.max_body:
                    await JSONResponse({"detail": "Corpo da requisição muito grande."}, status_code=413)(
                        scope, receive, send_with_mode)
                    return
                body.extend(chunk)
                if not message.get("more_body", False):
                    break

            delivered = False

            async def receive_body() -> Message:
                nonlocal delivered
                if not delivered:
                    delivered = True
                    return {"type": "http.request", "body": bytes(body), "more_body": False}
                return await receive()

            await self.app(scope, receive_body, send_with_mode)

        try:
            await asyncio.wait_for(process(), timeout=self.timeout)
        except TimeoutError:
            await JSONResponse({"detail": "A requisição demorou demais. Tente novamente em instantes."},
                               status_code=504)(scope, receive, send_with_mode)
