"""GET /hawkes — cascade risk flags (F8)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.schemas.hawkes import HawkesRes
from backend.services import hawkes_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


def _hawkes(ctx: AppCtx, date: str, s_int: int) -> dict:
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    flags = hawkes_svc.enriched_flags(ctx, date, s_int, names)
    return {"flags": flags, "date": date, "shift": int(s_int), "mode": "hawkes"}


@router.get("/hawkes", response_model=HawkesRes, tags=["forecast"])
async def hawkes(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
) -> HawkesRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(_hawkes, ctx, d, s_int)
    return HawkesRes(**out)