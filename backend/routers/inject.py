"""POST /inject-event — planned event spike -> re-solved frame (proposal)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend import precompute
from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.schemas.inject import InjectReq, InjectRes
from backend.services.optimize_svc import demand_for
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


def _inject(ctx: AppCtx, date: str, s_int: int, corridor: int,
            magnitude: float | None, p: int, robust: bool) -> dict:
    """BLOCKING: spike one corridor's demand and re-solve MEXCLP."""
    key = cache_key("inject", date=date, shift=s_int, corridor=int(corridor),
                    mag=(float(magnitude) if magnitude is not None else None),
                    p=int(p), robust=bool(robust))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    demand = demand_for(ctx, date, s_int, robust)
    sol = precompute.inject_planned_event(
        demand, ctx.pc_ctx, int(corridor), int(p), spike_to=magnitude
    )
    inj = sol.get("injected_demand") or []
    risk = {str(i): float(v) for i, v in enumerate(inj)}
    out = {
        "risk": risk,
        "placement": {str(k): int(v) for k, v in (sol.get("placement") or {}).items()},
        "coverage_pct": float(sol.get("coverage_pct") or 0.0),
        "exp_resp_min": (float(sol["exp_resp_min"]) if sol.get("exp_resp_min") is not None else None),
        "diversions": sol.get("diversion") if sol.get("diversion") else None,
        "injected_corridor": int(sol.get("injected_corridor", corridor)),
        "spike_to": float(sol.get("spike_to") or 0.0),
        "date": date,
        "shift": int(s_int),
        "proposal": True,
    }
    ctx.cache.set(key, out, ttl=600)
    return out


@router.post("/inject-event", response_model=InjectRes, tags=["compute"])
async def inject_event(req: InjectReq, ctx: AppCtx = Depends(get_ctx)) -> InjectRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    p = int(req.p) if req.p is not None else int(ctx.cfg.p_units)

    out = await run_in_threadpool(
        _inject, ctx, date, s_int, int(req.corridor), req.magnitude, p, bool(req.robust)
    )
    return InjectRes(**out)
