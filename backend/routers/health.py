"""Liveness + readiness."""
from __future__ import annotations

from fastapi import APIRouter, Request

from backend.schemas.common import HealthResp, ReadyResp

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResp)
async def health() -> HealthResp:
    """Liveness — always ok if the process is up."""
    return HealthResp(status="ok")


@router.get("/ready", response_model=ReadyResp)
async def ready(request: Request) -> ReadyResp:
    """Readiness — true once artifacts are loaded into app.state."""
    ctx = getattr(request.app.state, "appctx", None)
    loaded = bool(ctx is not None and ctx.forecast is not None)
    return ReadyResp(ready=loaded)
