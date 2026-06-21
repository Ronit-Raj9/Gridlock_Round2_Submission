"""POST /draft-order — template draft order with grounded numbers."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.draft_order import DraftOrderReq, DraftOrderRes
from backend.services import draft_order_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.post("/draft-order", response_model=DraftOrderRes, tags=["compute"])
async def draft_order(req: DraftOrderReq, ctx: AppCtx = Depends(get_ctx)) -> DraftOrderRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(
        draft_order_svc.draft, ctx, date, s_int, req.type, req.corridor, req.event,
    )
    return DraftOrderRes(**out)