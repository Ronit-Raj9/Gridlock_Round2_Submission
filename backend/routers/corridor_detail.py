"""GET /corridors/{id}/detail — corridor drill-down."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.schemas.corridor_detail import CorridorDetailRes
from backend.services import corridor_detail_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.get("/corridors/{corridor_id}/detail", response_model=CorridorDetailRes, tags=["corridors"])
async def corridor_detail(
    corridor_id: int,
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
) -> CorridorDetailRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(corridor_detail_svc.detail, ctx, int(corridor_id), d, s_int)
    return CorridorDetailRes(**out)