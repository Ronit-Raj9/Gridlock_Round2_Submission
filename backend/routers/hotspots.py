"""GET /hotspots — top-K corridors by lambda_upper."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.schemas.hotspots import HotspotsRes
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


def _hotspots(ctx: AppCtx, date: str, s_int: int, k: int) -> dict:
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    fc = ctx.forecast
    items: list[dict] = []
    if fc is not None:
        sub = fc[(fc["date"] == date) & (fc["shift_id"] == int(s_int))]
        sub = sub.sort_values("lambda_upper", ascending=False).head(int(k))
        for rank_i, row in enumerate(sub.itertuples(), start=1):
            cid = int(row.corridor_id)
            items.append({
                "corridor_id": cid,
                "corridor_name": names.get(cid) or names.get(str(cid)),
                "lambda_upper": round(float(row.lambda_upper), 4),
                "rank": rank_i,
            })
    return {"hotspots": items, "date": date, "shift": int(s_int), "k": int(k)}


@router.get("/hotspots", response_model=HotspotsRes, tags=["forecast"])
async def hotspots(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
    k: int = Query(default=5, ge=1, le=50),
) -> HotspotsRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(_hotspots, ctx, d, s_int, int(k))
    return HotspotsRes(**out)