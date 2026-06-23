"""POST /close-corridor — what-if closure re-solve."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend import precompute
from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.schemas.close_corridor import CloseCorridorReq, CloseCorridorRes
from backend.services.optimize_svc import demand_for
from backend.util import BadRequest, resolve_date, shift_to_api, shift_to_internal

router = APIRouter()


def _close(ctx: AppCtx, date: str, s_int: int, corridor: int, p: int, robust: bool) -> dict:
    key = cache_key("close_corridor", date=date, shift=s_int, corridor=corridor,
                    p=p, robust=robust)
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    tau = float(ctx.cfg.tau_min)
    demand = demand_for(ctx, date, s_int, robust)
    base = precompute.baseline_no_action(demand, ctx.pc_ctx, int(p), tau_min=tau)
    sol = precompute.close_corridor(demand, ctx.pc_ctx, int(corridor), int(p), tau_min=tau)

    cov = float(sol.get("coverage_pct") or 0.0)
    base_cov = float(base.get("coverage_pct") or 0.0)
    exp_resp = float(sol["exp_resp_min"]) if sol.get("exp_resp_min") is not None else None
    base_resp = float(base["exp_resp_min"]) if base.get("exp_resp_min") is not None else None

    out = {
        "placement": {str(k): int(v) for k, v in (sol.get("placement") or {}).items()},
        "coverage_pct": cov,
        "exp_resp_min": exp_resp,
        "baseline_coverage_pct": base_cov,
        "baseline_exp_resp_min": base_resp,
        "delta_coverage": round(cov - base_cov, 4),
        "delta_resp": (round(exp_resp - base_resp, 4) if exp_resp is not None and base_resp is not None else None),
        "diversion": sol.get("diversion"),
        "closed_corridor": int(sol.get("closed_corridor", corridor)),
        "date": date,
        "shift": int(s_int),
        "proposal": True,
    }
    ctx.cache.set(key, out, ttl=600)
    return out


@router.post("/close-corridor", response_model=CloseCorridorRes, tags=["compute"])
async def close_corridor(req: CloseCorridorReq, ctx: AppCtx = Depends(get_ctx)) -> CloseCorridorRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    p = int(req.p) if req.p is not None else int(ctx.cfg.p_units)

    out = await run_in_threadpool(
        _close, ctx, date, s_int, int(req.corridor), p, bool(req.robust),
    )
    out["shift"] = shift_to_api(out["shift"])
    return CloseCorridorRes(**out)