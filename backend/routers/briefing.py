"""GET /briefing + POST /briefing/approve — grounded shift briefing (HITL)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.briefing import BriefingApproveReq, BriefingApproveRes, BriefingRes
from backend.schemas.common import ShiftId
from backend.services import briefing_approve_svc, briefing_svc
from backend.settings import settings
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.get("/briefing", response_model=BriefingRes, tags=["briefing"])
async def briefing(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
) -> BriefingRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    out = await run_in_threadpool(
        briefing_svc.briefing, ctx, d, s_int, bool(settings.enable_llm)
    )
    return BriefingRes(**out)


@router.post("/briefing/approve", response_model=BriefingApproveRes, tags=["hitl"])
def approve_briefing(
    req: BriefingApproveReq,
    ctx: AppCtx = Depends(get_ctx),
) -> BriefingApproveRes:
    try:
        d = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = briefing_approve_svc.approve(d, s_int, briefing_id=req.id)
    return BriefingApproveRes(**out)
