"""GET /hawkes — cascade risk flags (F8)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.schemas.hawkes import HawkesRes
from backend.util import BadRequest, resolve_date, shift_to_internal
from src.hawkes import cascade_flags

router = APIRouter()


def _hawkes(ctx: AppCtx, date: str, s_int: int) -> dict:
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    fc = ctx.forecast
    flags: list[dict] = []
    if fc is not None and ctx.tt is not None:
        sub = fc[(fc["date"] == date) & (fc["shift_id"] == int(s_int))]
        tau = float((ctx.pc_ctx or {}).get("tau_min") or ctx.cfg.tau_min)
        raw = cascade_flags(sub, ctx.tt, tau)
        for item in raw:
            cid = int(item["corridor_id"])
            risk = float(item["cascade_risk"])
            trig = item.get("trigger_corridor")
            flags.append({
                "corridor_id": cid,
                "corridor_name": names.get(cid) or names.get(str(cid)),
                "cascade_risk": risk,
                "trigger_corridor": int(trig) if trig is not None else None,
                "flag": risk >= 0.55,
            })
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