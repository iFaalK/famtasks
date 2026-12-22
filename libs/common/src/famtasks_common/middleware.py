# Pure ASGI, so it also covers WebSockets. Writes the access log: uvicorn runs with
# --no-access-log.

from __future__ import annotations

import logging
import re
import time
import uuid

from starlette.datastructures import Headers, MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from famtasks_common.logs import request_id_var

REQUEST_ID_HEADER = "X-Request-ID"
_QUIET_PATHS = ("/health", "/ready", "/metrics")
# Paths that carry a secret (the iCal feed token) are logged without it, as nginx does.
_SECRET_PATH = re.compile(r"^(/api/calendar/ical/)[^/]+")

access_logger = logging.getLogger("famtasks.access")


class RequestContextMiddleware:
    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        incoming = Headers(scope=scope).get(REQUEST_ID_HEADER, "")
        request_id = incoming if 0 < len(incoming) <= 128 else uuid.uuid4().hex
        token = request_id_var.set(request_id)
        status_code = 500
        started = time.perf_counter()

        async def send_wrapper(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = message["status"]
                MutableHeaders(scope=message)[REQUEST_ID_HEADER] = request_id
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        finally:
            path = scope["path"]
            if scope["type"] == "http" and not path.endswith(_QUIET_PATHS):
                access_logger.info(
                    "%s %s %s",
                    scope["method"],
                    _SECRET_PATH.sub(r"\1***", path),
                    status_code,
                    extra={"status": status_code, "duration_ms": _ms_since(started)},
                )
            request_id_var.reset(token)


def _ms_since(started: float) -> float:
    return round((time.perf_counter() - started) * 1000, 2)
