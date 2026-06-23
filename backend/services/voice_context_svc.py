"""Layer B voice context — forward-looking forecast + actions (not live replay KPIs)."""
from __future__ import annotations

import hashlib
import os
from datetime import datetime, timezone

import orjson

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services import actions_svc, alerts_svc, ml_signals_svc, optimize_svc
from src.config import PATHS

_LAYER_B_ARTIFACT_KEYS = (
    "forecast",
    "allocation",
    "metrics",
    "severity_corridor",
    "clearance_corridor",
    "diversions",
)


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _parse_aware(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def _normalize_replay_t(replay_clock_t: str | None) -> str | None:
    """Minute-resolution normalized ISO timestamp for cache keys."""
    if not replay_clock_t:
        return None
    try:
        dt = _parse_aware(replay_clock_t).replace(second=0, microsecond=0)
        return dt.isoformat()
    except ValueError:
        return str(replay_clock_t)[:16]


def _loaded_at_iso(ctx: AppCtx) -> str:
    loaded_at = ctx.loaded_at
    if loaded_at.tzinfo is None:
        loaded_at = loaded_at.replace(tzinfo=timezone.utc)
    return loaded_at.isoformat()


def _data_as_of(ctx: AppCtx) -> str:
    """Latest Layer B artifact mtime, clamped to when artifacts were loaded."""
    mtimes: list[float] = []
    for key in _LAYER_B_ARTIFACT_KEYS:
        path = PATHS.get(key)
        if path and os.path.isfile(path):
            mtimes.append(os.path.getmtime(path))
    loaded_ts = ctx.loaded_at.timestamp()
    if mtimes:
        disk_ts = max(mtimes)
        ts = min(disk_ts, loaded_ts)
        return datetime.fromtimestamp(ts, tz=timezone.utc).isoformat()
    return _loaded_at_iso(ctx)


def _incidents_as_of(incidents: list[dict], replay_clock_t: str) -> list[dict]:
    """Filter helper (tests); delegates to alerts_svc canonical filter."""
    return alerts_svc.filter_incidents_as_of(incidents, replay_clock_t)


def build_context(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    tau: float = 12.0,
    robust: bool = True,
    replay_clock_t: str | None = None,
) -> dict:
    """Compose forward-looking ops snapshot from existing services."""
    key_kw: dict = {"date": date, "shift": int(shift_internal)}
    norm_t = _normalize_replay_t(replay_clock_t)
    if norm_t:
        key_kw["replay_t"] = norm_t
    key = cache_key("voice_context", **key_kw)
    if not replay_clock_t:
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
    forecast_top_ids = [item["corridor_id"] for item in forecast_top]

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

    incidents = alerts_svc.incidents_as_of(
        ctx, date, shift_internal, as_of_t=replay_clock_t, max_n=12,
    )
    unacked_incidents = [
        {
            "id": inc.id,
            "corridor_id": int(inc.corridor),
            "corridor_name": inc.corridor_name,
            "tier": str(inc.tier or "watch"),
            "ts": str(inc.ts or ""),
        }
        for inc in incidents
        if not inc.acked
    ][:5]

    severity_top = ml_signals_svc.severity_top(ctx, date, shift_internal, names, k=3)
    clearance_hints = ml_signals_svc.clearance_hints(ctx, forecast_top_ids, names)
    hawkes_flags = ml_signals_svc.hawkes_flags(ctx, date, shift_internal, names)
    model_card = ml_signals_svc.model_card_summary(ctx)
    diversion_ready = ml_signals_svc.diversion_ready(ctx, forecast_top_ids)

    built_at = _loaded_at_iso(ctx)
    payload = {
        "as_of": built_at,
        "forecast_top": forecast_top,
        "top_actions": top_actions,
        "unacked_incidents": unacked_incidents,
        "severity_top": severity_top,
        "clearance_hints": clearance_hints,
        "hawkes_flags": hawkes_flags,
        "model_card": model_card,
        "diversion_ready": diversion_ready,
        "data_as_of": _data_as_of(ctx),
        "t": replay_clock_t,
    }
    blob = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
    payload["etag"] = hashlib.sha256(blob).hexdigest()[:16]

    if not replay_clock_t:
        ctx.cache.set(key, payload, ttl=45)
    return payload
