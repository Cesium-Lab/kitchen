"""Structured JSON logging, request IDs and per-request response hardening."""

from __future__ import annotations

import json
import logging
import re
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from starlette.types import ASGIApp, Message, Receive, Scope, Send

REQUEST_ID_HEADER = "x-request-id"
_SAFE_REQUEST_ID = re.compile(r"^[A-Za-z0-9-]{8,64}$")
_request_id: ContextVar[str | None] = ContextVar("request_id", default=None)

access_logger = logging.getLogger("kitchen.access")


def current_request_id() -> str | None:
    return _request_id.get()


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Only whitelisted ``extra`` keys are emitted."""

    EXTRA_KEYS: tuple[str, ...] = ("method", "route", "status", "latency_ms")

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        request_id = current_request_id()
        if request_id:
            payload["request_id"] = request_id
        for key in self.EXTRA_KEYS:
            if key in record.__dict__:
                payload[key] = record.__dict__[key]
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


class _KitchenHandler(logging.StreamHandler):  # type: ignore[type-arg]
    """Marker type so repeated configuration replaces only our own handler."""


def configure_logging(level: str) -> None:
    handler = _KitchenHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [h for h in root.handlers if not isinstance(h, _KitchenHandler)]
    root.addHandler(handler)
    root.setLevel(level)
    # HTTP client libraries log full URLs (query strings) at INFO.
    for name in ("httpx", "httpx2", "httpcore"):
        logging.getLogger(name).setLevel(logging.WARNING)
    # Uvicorn's own access log would duplicate ours and includes query strings.
    logging.getLogger("uvicorn.access").disabled = True
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []
        logging.getLogger(name).propagate = True


def route_template(scope: Scope) -> str:
    """Path with matched parameter values replaced by ``{name}``.

    Logged instead of the raw path so IDs and barcodes never reach logs. Rebuilt from
    ``path_params`` because nested FastAPI routers report only their own prefix.
    """
    if scope.get("route") is None:
        return "unmatched"
    params: dict[str, object] = scope.get("path_params") or {}
    by_value = {str(value): name for name, value in params.items()}
    segments = str(scope.get("path", "")).split("/")
    return "/".join(f"{{{by_value[s]}}}" if s in by_value else s for s in segments)


class RequestContextMiddleware:
    """Assigns a request ID, logs one access line, and sets API response headers.

    API responses are always ``Cache-Control: no-store`` (spec §8) so neither the
    browser HTTP cache nor the service worker keep personalised data.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        incoming = None
        for name, value in scope.get("headers", []):
            if name == REQUEST_ID_HEADER.encode():
                incoming = value.decode("latin-1")
                break
        request_id = (
            incoming if incoming and _SAFE_REQUEST_ID.match(incoming) else str(uuid.uuid4())
        )
        token = _request_id.set(request_id)
        start = time.perf_counter()
        status_holder: dict[str, int] = {"status": 500}
        started = False

        async def send_wrapper(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                started = True
                status_holder["status"] = message["status"]
                headers = list(message.get("headers", []))
                headers.append((REQUEST_ID_HEADER.encode(), request_id.encode()))
                headers.append((b"cache-control", b"no-store"))
                headers.append((b"x-content-type-options", b"nosniff"))
                message["headers"] = headers
            await send(message)

        try:
            await self.app(scope, receive, send_wrapper)
        except Exception:
            # Handled here (not by Starlette's outer ServerErrorMiddleware) so the
            # 500 envelope still carries the request ID.
            logging.getLogger("kitchen.errors").exception("unhandled exception")
            if started:
                raise
            body = json.dumps(
                {
                    "error": {
                        "code": "INTERNAL_ERROR",
                        "message": "Something went wrong. Please retry.",
                        "details": {},
                        "request_id": request_id,
                    }
                }
            ).encode()
            await send_wrapper(
                {
                    "type": "http.response.start",
                    "status": 500,
                    "headers": [
                        (b"content-type", b"application/json"),
                        (b"content-length", str(len(body)).encode()),
                    ],
                }
            )
            await send_wrapper({"type": "http.response.body", "body": body})
        finally:
            access_logger.info(
                "request",
                extra={
                    "method": scope.get("method"),
                    "route": route_template(scope),
                    "status": status_holder["status"],
                    "latency_ms": round((time.perf_counter() - start) * 1000, 1),
                },
            )
            _request_id.reset(token)
