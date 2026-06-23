"""Liveness + readiness."""
from __future__ import annotations

from fastapi import APIRouter, Request

from backend.schemas.common import HealthResp, ReadyResp

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResp)
async def health() -> HealthResp:
    """Liveness — always ok if the process is up."""
    return HealthResp(status="ok")


def _artifacts_ready(ctx) -> bool:
    """Forecast plus precompute context (or corridors) — optimize needs pc_ctx."""
    if ctx is None or ctx.forecast is None:
        return False
    if ctx.pc_ctx:
        return True
    return ctx.corridors is not None and len(ctx.corridors) > 0


@router.get("/ready", response_model=ReadyResp)
async def ready(request: Request) -> ReadyResp:
    """Readiness — true once artifacts are loaded into app.state."""
    ctx = getattr(request.app.state, "appctx", None)
    return ReadyResp(ready=_artifacts_ready(ctx))
