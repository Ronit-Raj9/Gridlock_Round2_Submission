"""Simulate service — score an arbitrary placement vs baselines.

Wraps ``src.simulate.expected_response`` (the Larson 2-level digital twin) for the
user-supplied placement, and ``precompute.baseline_no_action`` for the
no-pre-positioning comparison. Pure read + score; cheap, but still routed through
the threadpool by the router for consistency.
"""
from __future__ import annotations

import numpy as np

from src import simulate as SIM

from backend import precompute
from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services.optimize_svc import demand_for, _n


def _norm_placement(placement: dict) -> dict[int, int]:
    """Coerce {str|int: int} -> {int: int}, dropping zero/empty units."""
    out: dict[int, int] = {}
    for k, v in (placement or {}).items():
        try:
            ki, vi = int(k), int(v or 0)
        except (TypeError, ValueError):
            continue
        if vi > 0:
            out[ki] = vi
    return out


def simulate(ctx: AppCtx, date: str, shift_internal: int, placement: dict,
             p: int | None, tau: float | None, robust: bool) -> dict:
    """Score ``placement`` and compare to the no-action baseline. BLOCKING."""
    pc = ctx.pc_ctx or {}
    tau_min = float(tau if tau is not None else pc.get("tau_min", 12.0))
    q = float(pc.get("q", 0.2))
    tt = np.asarray(pc.get("tt"))

    plc = _norm_placement(placement)
    p_eff = int(p) if p is not None else (sum(plc.values()) or int(ctx.cfg.p_units))

    # orjson cache_key needs str keys -> serialize placement as sorted items
    plc_key = sorted((str(k), int(v)) for k, v in plc.items())
    key = cache_key("simulate", date=date, shift=int(shift_internal),
                    placement=plc_key, p=p_eff, tau=tau_min, robust=bool(robust))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    demand = demand_for(ctx, date, shift_internal, robust)

    sim = SIM.expected_response(demand, plc, tt, q, tau_min)
    base = precompute.baseline_no_action(demand, pc, p_eff, tau_min=tau_min)

    out = {
        "coverage": float(sim["coverage_pct"]),
        "exp_resp": (float(sim["exp_resp_min"]) if sim["exp_resp_min"] is not None
                     and np.isfinite(sim["exp_resp_min"]) else None),
        "vs_baselines": {
            "no_action": {
                "coverage": float(base["coverage_pct"]),
                "exp_resp": (float(base["exp_resp_min"]) if base["exp_resp_min"] is not None
                             and np.isfinite(base["exp_resp_min"]) else None),
            }
        },
        "date": date,
        "shift": int(shift_internal),
        "proposal": True,
    }
    ctx.cache.set(key, out, ttl=600)
    return out
