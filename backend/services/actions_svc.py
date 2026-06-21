"""Ranked action recommendations from forecast + optimize."""
from __future__ import annotations

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services import drivers_svc, optimize_svc



def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _conf_level(ctx: AppCtx) -> float:
    m = ctx.metrics or {}
    try:
        v = m.get("picp_0.90")
        if v is not None and v == v:
            return float(v)
    except (TypeError, ValueError):
        pass
    return 0.90


def _eta_for_corridor(ctx: AppCtx, date: str, shift_internal: int,
                      corridor_id: int, p: int) -> float | None:
    """Per-corridor expected response from precomputed frame if available."""
    frames = (ctx.frames or {}).get("frames", {})
    meta = (ctx.frames or {}).get("meta", {})
    fv = frames.get((str(date), int(shift_internal), int(p)))
    if not fv:
        return None
    by = fv.get("by_corridor") or {}
    entry = by.get(corridor_id) or by.get(str(corridor_id))
    if entry and entry.get("exp_resp") is not None:
        return float(entry["exp_resp"])
    return float(fv["exp_resp_min"]) if fv.get("exp_resp_min") is not None else None


def _title(rank: int, units: int, name: str) -> str:
    if rank == 1:
        return f"Deploy {units} officer{'s' if units != 1 else ''} to {name}"
    if rank == 2:
        return f"Pre-position {units} unit{'s' if units != 1 else ''} at {name}"
    if rank == 3:
        return f"Watch {name} — elevated forecast"
    return f"Monitor {name} — secondary risk"


def recommend(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    p: int,
    tau: float,
    robust: bool,
    max_actions: int = 8,
) -> dict:
    """Build ranked action list from forecast risk + MEXCLP placement."""
    key = cache_key(
        "actions", date=date, shift=int(shift_internal), p=int(p),
        tau=float(tau), robust=bool(robust),
    )
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    fc = ctx.forecast
    if fc is None:
        out = {"actions": [], "date": date, "shift": int(shift_internal), "proposal": True}
        ctx.cache.set(key, out, ttl=300)
        return out

    sub = fc[(fc["date"] == date) & (fc["shift_id"] == int(shift_internal))]
    ranked = sub.sort_values("lambda_upper", ascending=False)
    if ranked.empty:
        out = {"actions": [], "date": date, "shift": int(shift_internal), "proposal": True}
        ctx.cache.set(key, out, ttl=300)
        return out

    sol = optimize_svc.solve(ctx, date, shift_internal, int(p), float(tau), bool(robust))
    placement = sol.get("placement") or {}
    names = _names(ctx)
    fc_conf = _conf_level(ctx)

    max_upper = float(ranked["lambda_upper"].max()) or 1.0
    fleet_eta = sol.get("exp_resp_min")

    actions: list[dict] = []
    for rank_i, row in enumerate(ranked.head(max_actions).itertuples(), start=1):
        cid = int(row.corridor_id)
        upper = float(row.lambda_upper)
        units = int(placement.get(str(cid), 0))
        confidence = min(1.0, fc_conf * min(1.0, upper / max_upper))
        confidence = round(confidence, 3)
        eta = _eta_for_corridor(ctx, date, shift_internal, cid, int(p))
        if eta is None and fleet_eta is not None:
            eta = float(fleet_eta)

        cname = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
        actions.append({
            "id": f"action-{date}-{shift_internal}-{cid}",
            "rank": rank_i,
            "title": _title(rank_i, max(units, 1), cname),
            "corridor_id": cid,
            "corridor_name": cname,
            "units": units,
            "eta_min": round(eta, 2) if eta is not None else None,
            "confidence": confidence,
            "why": drivers_svc.top_drivers(date, shift_internal, cid, k=3),
            "abstain": confidence < 0.5,
        })

    out = {
        "actions": actions,
        "date": date,
        "shift": int(shift_internal),
        "p": int(p),
        "tau": float(tau),
        "robust": bool(robust),
        "proposal": True,
    }
    ctx.cache.set(key, out, ttl=300)
    return out