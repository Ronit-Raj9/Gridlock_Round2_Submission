"""Optimize service — thin wrapper over ``precompute.solve_placement``.

LEARNED forecast (demand_vector) -> PRESCRIBED placement (MEXCLP via solve_mexclp,
scored with the Larson sim). No model/OR math here; we only assemble inputs,
call the pure helper, cache, and shape the response. The blocking solve runs in a
threadpool at the router layer.
"""
from __future__ import annotations

import numpy as np

from backend import precompute
from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key


def _n(ctx: AppCtx) -> int:
    pc = ctx.pc_ctx or {}
    if pc.get("n"):
        return int(pc["n"])
    if ctx.corridors is not None:
        return int(len(ctx.corridors))
    return 21


def demand_for(ctx: AppCtx, date: str, shift_internal: int, robust: bool) -> np.ndarray:
    """Per-corridor demand vector for (date, shift). robust -> lambda_upper."""
    col = "lambda_upper" if robust else "lambda_point"
    return precompute.demand_vector(ctx.forecast, date, int(shift_internal), _n(ctx), col=col)


def solve(ctx: AppCtx, date: str, shift_internal: int, p: int, tau: float,
          robust: bool) -> dict:
    """Run (or cache-hit) the MEXCLP solve for the given params. BLOCKING.

    Returns the raw ``solve_placement`` dict augmented with the request echo.
    Caller wraps this in ``run_in_threadpool``.
    """
    key = cache_key("optimize", date=date, shift=int(shift_internal), p=int(p),
                    tau=float(tau), robust=bool(robust))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    demand = demand_for(ctx, date, shift_internal, robust)
    sol = precompute.solve_placement(demand, ctx.pc_ctx, int(p), tau_min=float(tau))

    placement = {str(k): int(v) for k, v in (sol.get("placement") or {}).items()}
    out = {
        "placement": placement,
        "coverage_pct": float(sol.get("coverage_pct") or 0.0),
        "exp_resp_min": (float(sol["exp_resp_min"]) if sol.get("exp_resp_min") is not None else None),
        "gini": (float(sol["gini"]) if sol.get("gini") is not None else None),
        "basis": "LEARNED+PRESCRIBED",
        "proposal": True,
        "date": date,
        "shift": int(shift_internal),
        "p": int(p),
        "tau": float(tau),
        "robust": bool(robust),
        "status": sol.get("status"),
    }
    ctx.cache.set(key, out, ttl=900)
    return out
