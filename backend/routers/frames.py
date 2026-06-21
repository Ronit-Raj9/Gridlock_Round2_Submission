"""GET /frames?date — precomputed replay frames for a date (zero recompute)."""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Query
from starlette.concurrency import run_in_threadpool

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.services import frames_svc

router = APIRouter(tags=["frames"])


@router.get("/frames")
async def get_frames(
    date: str | None = Query(None, description="YYYY-MM-DD; default = first demo date"),
    ctx: AppCtx = Depends(get_ctx),
) -> dict[str, Any]:
    """All frames for ``date``, grouped by shift then p (see frames_svc)."""
    return await run_in_threadpool(frames_svc.get_frames, ctx, date)
