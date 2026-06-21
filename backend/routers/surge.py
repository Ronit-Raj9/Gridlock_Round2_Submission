"""GET /surge — early warning from event metadata + forecast spikes."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.schemas.surge import SurgeRes
from backend.services import surge_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.get("/surge", response_model=SurgeRes, tags=["forecast"])
async def surge(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
) -> SurgeRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(surge_svc.warnings, ctx, d, s_int)
    return SurgeRes(**out)