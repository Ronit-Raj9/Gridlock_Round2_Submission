"""RFC-7807 (problem+json) exception handlers.

All errors serialize to ``application/problem+json`` with the
:class:`backend.schemas.common.Problem` shape. ``register_error_handlers(app)``
wires handlers for:
  - :class:`backend.util.BadRequest`           -> 422
  - :class:`fastapi.HTTPException`             -> its status
  - :class:`RequestValidationError`            -> 422
  - any other ``Exception``                    -> 500
"""
from __future__ import annotations

import logging

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import ORJSONResponse

from backend.schemas.common import Problem
from backend.util import BadRequest

log = logging.getLogger("prahari.errors")

_PROBLEM_MEDIA = "application/problem+json"


def _problem_response(status: int, title: str, detail: str | None,
                      type_: str = "about:blank") -> ORJSONResponse:
    body = Problem(type=type_, title=title, status=status, detail=detail).model_dump()
    return ORJSONResponse(status_code=status, content=body, media_type=_PROBLEM_MEDIA)


def register_error_handlers(app: FastAPI) -> None:
    """Attach RFC-7807 handlers to ``app``."""

    @app.exception_handler(BadRequest)
    async def _bad_request(_req: Request, exc: BadRequest):  # noqa: ANN202
        return _problem_response(422, "Unprocessable Entity", str(exc),
                                 type_="urn:prahari:bad-request")

    @app.exception_handler(RequestValidationError)
    async def _validation(_req: Request, exc: RequestValidationError):  # noqa: ANN202
        return _problem_response(422, "Validation Error", str(exc.errors()),
                                 type_="urn:prahari:validation")

    @app.exception_handler(HTTPException)
    async def _http_exc(_req: Request, exc: HTTPException):  # noqa: ANN202
        return _problem_response(exc.status_code, str(exc.detail) or "HTTP Error",
                                 exc.detail if isinstance(exc.detail, str) else None)

    @app.exception_handler(Exception)
    async def _unhandled(req: Request, exc: Exception):  # noqa: ANN202
        rid = getattr(req.state, "request_id", None)
        log.exception("unhandled error", extra={"request_id": rid})
        return _problem_response(500, "Internal Server Error",
                                 "An unexpected error occurred.",
                                 type_="urn:prahari:internal")
