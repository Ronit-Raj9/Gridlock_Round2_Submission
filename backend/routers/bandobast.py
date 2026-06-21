"""POST /bandobast — planned-event force order."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.bandobast import BandobastReq, BandobastRes
from backend.services import bandobast_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.post("/bandobast", response_model=BandobastRes, tags=["compute"])
async def bandobast(req: BandobastReq, ctx: AppCtx = Depends(get_ctx)) -> BandobastRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    out = await run_in_threadpool(
        bandobast_svc.plan,
        ctx,
        str(req.event_type),
        int(req.venue_corridor),
        int(req.expected_crowd),
        date,
        s_int,
        int(req.p) if req.p is not None else None,
    )
    return BandobastRes(**out)