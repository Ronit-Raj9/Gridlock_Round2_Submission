"""Structured JSON logging + request-id middleware factory.

``configure_logging()`` installs a JSON formatter on the root logger.
``RequestIdMiddleware`` assigns/propagates an ``X-Request-ID`` per request and
logs one structured access line (method, path, status, duration_ms, request_id).
"""
from __future__ import annotations

import logging
import sys
import time
import uuid

import orjson
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

REQUEST_ID_HEADER = "X-Request-ID"
_access_log = logging.getLogger("prahari.access")


class _JsonFormatter(logging.Formatter):
    """Minimal JSON log formatter (orjson). Includes any ``extra`` dict fields."""

    _RESERVED = set(logging.LogRecord("", 0, "", 0, "", (), None).__dict__) | {
        "message", "asctime"
    }

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(record.created)),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        for k, v in record.__dict__.items():
            if k not in self._RESERVED and not k.startswith("_"):
                payload[k] = v
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return orjson.dumps(payload, default=str).decode()


def configure_logging(level: int = logging.INFO) -> None:
    """Install the JSON formatter on the root logger (idempotent)."""
    root = logging.getLogger()
    root.setLevel(level)
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(_JsonFormatter())
    root.addHandler(handler)


class RequestIdMiddleware(BaseHTTPMiddleware):
    """Attach a request id, time the request, emit one structured access log."""

    async def dispatch(self, request: Request, call_next):
        rid = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
        request.state.request_id = rid
        t0 = time.perf_counter()
        status = 500
        try:
            response: Response = await call_next(request)
            status = response.status_code
            return response
        finally:
            dur_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            _access_log.info(
                "request",
                extra={
                    "request_id": rid,
                    "method": request.method,
                    "path": request.url.path,
                    "status": status,
                    "duration_ms": dur_ms,
                },
            )
        # ensure header on the response (set after call_next returns)


async def add_request_id_header(request: Request, call_next):
    """Alt functional middleware: also stamps the response header.

    Registered in addition to / instead of the class above when a plain
    ``@app.middleware('http')`` style is preferred. Kept for flexibility.
    """
    rid = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
    request.state.request_id = rid
    response = await call_next(request)
    response.headers[REQUEST_ID_HEADER] = rid
    return response
