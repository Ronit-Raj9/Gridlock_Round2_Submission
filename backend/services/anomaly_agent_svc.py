"""Proactive anomaly scan over forecast — contest-safe, no external feeds."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

from backend.data.artifacts import AppCtx
from backend.services.optimize_svc import demand_for

_TIER_WATCH = 1.5
_TIER_WARNING = 3.0
_TIER_CRITICAL = 6.0


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _tier(risk: float) -> str | None:
    if risk >= _TIER_CRITICAL:
        return "critical"
    if risk >= _TIER_WARNING:
        return "warning"
    if risk >= _TIER_WATCH:
        return "watch"
    return None


def scan(ctx: AppCtx, date: str, shift_internal: int, max_n: int = 8) -> list[dict]:
    """Return proactive alert.tier payloads from forecast spikes."""
    risk = demand_for(ctx, date, shift_internal, robust=True)
    names = _names(ctx)
    pos = risk[risk > 0]
    median = float(np.median(pos)) if pos.size else 1.0
    try:
        base = datetime.fromisoformat(str(date)).replace(tzinfo=timezone.utc)
    except ValueError:
        base = datetime.now(timezone.utc)

    ranked = sorted(
        ((int(i), float(risk[i])) for i in range(len(risk))),
        key=lambda t: t[1], reverse=True,
    )
    alerts: list[dict] = []
    for cid, r in ranked:
        tier = _tier(r)
        if tier is None:
            continue
        delta_pct = round(((r - median) / max(median, 1e-6)) * 100.0, 0)
        cname = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
        alerts.append({
            "id": f"alert-{date}-{shift_internal}-{cid}",
            "event": "alert.tier",
            "tier": tier,
            "corridor_id": cid,
            "corridor_name": cname,
            "lambda_upper": round(r, 3),
            "delta_pct": delta_pct,
            "message": (
                f"Surge forming on {cname} — pre-position now"
                if tier == "critical" else
                f"Elevated λ on {cname} — watch next 30 min"
                if tier == "warning" else
                f"Drift detected on {cname}"
            ),
            "ts": (base + timedelta(minutes=len(alerts) * 11)).isoformat(),
            "replay": True,
            "source": "anomaly-agent",
        })
        if len(alerts) >= max_n:
            break
    return alerts