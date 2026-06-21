"""GET /shift-plan — per-shift corridor recommendations + attendance gaps."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.shift_plan import ShiftPlanRes
from backend.services import shift_plan_svc
from backend.util import BadRequest, resolve_date

router = APIRouter()


@router.get("/shift-plan", response_model=ShiftPlanRes, tags=["staffing"])
async def shift_plan(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
) -> ShiftPlanRes:
    try:
        d = resolve_date(ctx, date)
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(shift_plan_svc.plan, ctx, d)
    return ShiftPlanRes(**out)