"""FastAPI dependencies (DI accessors)."""
from __future__ import annotations

from fastapi import Request

from backend.data.artifacts import AppCtx


def get_ctx(request: Request) -> AppCtx:
    """Return the loaded :class:`AppCtx` from app.state (set at lifespan)."""
    return request.app.state.appctx
