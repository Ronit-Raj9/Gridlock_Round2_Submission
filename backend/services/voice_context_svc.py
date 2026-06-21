"""Layer B voice context — forward-looking forecast + actions (not live replay KPIs)."""
from __future__ import annotations

import hashlib
from datetime import datetime, timezone

import orjson

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services import actions_svc, alerts_svc, optimize_svc


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def build_context(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    tau: float = 12.0,
    robust: bool = True,
) -> dict:
    """Compose forward-looking ops snapshot from existing services."""
    key = cache_key("voice_context", date=date, shift=int(shift_internal))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    p = int(ctx.cfg.p_units)
    names = _names(ctx)

    vec = optimize_svc.demand_for(ctx, date, shift_internal, robust=robust)
    ranked = sorted(
        ((int(i), float(vec[i])) for i in range(len(vec))),
        key=lambda t: t[1],
        reverse=True,
    )[:5]
    forecast_top = [
        {
            "corridor_id": cid,
            "corridor_name": names.get(cid) or names.get(str(cid)) or f"Corridor {cid}",
            "predicted": round(risk, 1),
        }
        for cid, risk in ranked
        if risk > 0
    ]

    actions_out = actions_svc.recommend(
        ctx, date, shift_internal, p, float(tau), bool(robust),
    )
    top_actions = [
        {
            "id": a["id"],
            "rank": int(a["rank"]),
            "title": a["title"],
            "corridor_id": int(a["corridor_id"]),
            "corridor_name": a.get("corridor_name") or f"Corridor {a['corridor_id']}",
            "units": int(a.get("units") or 0),
            "confidence": float(a.get("confidence") or 0.0),
        }
        for a in (actions_out.get("actions") or [])[:5]
    ]

    incidents = alerts_svc.derive_incidents(ctx, date, shift_internal, max_n=12)
    unacked_incidents = [
        {
            "id": inc["id"],
            "corridor_id": int(inc["corridor"]),
            "corridor_name": inc.get("corridor_name"),
            "tier": str(inc.get("tier") or "watch"),
            "ts": str(inc.get("ts") or ""),
        }
        for inc in incidents
        if not inc.get("acked")
    ][:5]

    payload = {
        "as_of": datetime.now(timezone.utc).isoformat(),
        "forecast_top": forecast_top,
        "top_actions": top_actions,
        "unacked_incidents": unacked_incidents,
    }
    blob = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
    payload["etag"] = hashlib.sha256(blob).hexdigest()[:16]

    ctx.cache.set(key, payload, ttl=45)
    return payload