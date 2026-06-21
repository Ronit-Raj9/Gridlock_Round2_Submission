"""F28 — surge early-warning service (forecast spikes + inject presets)."""
from __future__ import annotations

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from src.surge import INJECT_PRESETS, surge_warnings

_TIER_CRITICAL = 0.75
_TIER_WARNING = 0.55

# Contest-safe proxy signals (no live Metro/social feeds).
_SIGNAL_TEMPLATES: dict[str, dict] = {
    "rcb-match": {
        "metro": (966_000, 600_000, "trips"),
        "social": (17_000_000, 2_000_000, "views"),
        "crowd": 280_000,
    },
    "rain-flood": {
        "rainfall": (142, 45, "mm"),
        "social": (1_200_000, 400_000, "views"),
        "crowd": 8_000,
    },
    "festival": {
        "ticketing": (42_000, 15_000, "tickets"),
        "social": (3_500_000, 900_000, "views"),
        "crowd": 45_000,
    },
}


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _tier(score: float) -> str:
    if score >= _TIER_CRITICAL:
        return "critical"
    if score >= _TIER_WARNING:
        return "warning"
    return "watch"


def _lambda_upper(ctx: AppCtx, date: str, shift_internal: int, corridor_id: int) -> float:
    fc = ctx.forecast
    if fc is None:
        return 0.0
    sub = fc[
        (fc["date"].astype(str) == str(date))
        & (fc["shift_id"] == int(shift_internal))
        & (fc["corridor_id"] == int(corridor_id))
    ]
    if sub.empty:
        return 0.0
    return float(sub["lambda_upper"].max())


def _median_lambda(ctx: AppCtx, corridor_id: int) -> float:
    fc = ctx.forecast
    if fc is None:
        return 1.0
    sub = fc[fc["corridor_id"] == int(corridor_id)]
    if sub.empty:
        return 1.0
    med = float(sub["lambda_upper"].median())
    return med if med > 0 else 1.0


def _delta_pct(value: float, baseline: float) -> float:
    if baseline <= 0:
        return 0.0
    return round(((value - baseline) / baseline) * 100.0, 0)


def _preset_for(corridor_id: int) -> dict | None:
    for p in INJECT_PRESETS:
        if int(p["corridor_id"]) == int(corridor_id):
            return p
    return None


def _build_signals(
    preset_id: str | None,
    lambda_upper: float,
    lambda_baseline: float,
) -> list[dict]:
    signals: list[dict] = []
    tmpl = _SIGNAL_TEMPLATES.get(preset_id or "", {})

    for key, label in (("metro", "Metro ridership"), ("rainfall", "Rainfall index"),
                       ("ticketing", "Ticketing proxy"), ("social", "Social buzz")):
        if key in tmpl:
            val, base, unit = tmpl[key]
            signals.append({
                "source": label,
                "value": float(val),
                "baseline": float(base),
                "delta_pct": _delta_pct(float(val), float(base)),
                "unit": unit,
            })

    if lambda_upper > 0:
        signals.append({
            "source": "Forecast λ upper",
            "value": round(lambda_upper, 2),
            "baseline": round(lambda_baseline, 2),
            "delta_pct": _delta_pct(lambda_upper, lambda_baseline),
            "unit": "incidents/h",
        })
    return signals


def _recommendation(preset: dict | None, cname: str, tier: str, crowd: int) -> str:
    if preset is not None:
        pid = str(preset.get("id", ""))
        if pid == "rcb-match":
            return (
                f"Pre-position 40+ officers on {cname} egress; activate bandobast "
                f"playbook 48h ahead for ~{crowd:,} dispersing crowd."
            )
        if pid == "rain-flood":
            return (
                f"Stage tow + PCR on {cname}; expect waterlogging backlog — "
                "pre-position 6 units before peak."
            )
        if pid == "festival":
            return (
                f"Watch {cname} ring roads; stage 2 PCR at venue by 16:00 "
                f"for ~{crowd:,} ingress."
            )
    if tier == "critical":
        return f"Surge risk on {cname} — pre-position units now and open bandobast review."
    if tier == "warning":
        return f"Elevated demand on {cname} — watch next 30 min and stage backup."
    return f"Monitor {cname} for drift; no immediate redeploy required."


def warnings(ctx: AppCtx, date: str, shift_internal: int) -> dict:
    """Return surge warnings for one replay date + shift."""
    fc = ctx.forecast
    if fc is None:
        return {
            "warnings": [],
            "date": date,
            "shift": int(shift_internal),
            "mode": "event-metadata",
            "proposal": True,
        }

    key = cache_key("surge", date=date, shift_id=shift_internal)
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    names = _names(ctx)
    raw = surge_warnings(fc, [date])
    out_warnings: list[dict] = []

    for item in raw:
        if str(item.get("date")) != str(date):
            continue
        cid = int(item["corridor_id"])
        score = float(item.get("score", 0.0))
        preset = _preset_for(cid)
        cname = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
        tier = _tier(score)
        lambda_upper = _lambda_upper(ctx, date, shift_internal, cid)
        lambda_baseline = _median_lambda(ctx, cid)
        preset_id = str(preset["id"]) if preset else None
        tmpl = _SIGNAL_TEMPLATES.get(preset_id or "", {})
        crowd = int(tmpl.get("crowd", max(5_000, int(score * 50_000))))

        event_name = (
            str(preset["label"]) if preset else f"Forecast spike — {cname}"
        )
        out_warnings.append({
            "id": f"surge-{date}-{shift_internal}-{cid}",
            "event_name": event_name,
            "venue_corridor": cid,
            "venue_name": cname,
            "event_date": date,
            "expected_crowd": crowd,
            "risk_score": round(score, 3),
            "tier": tier,
            "signals": _build_signals(preset_id, lambda_upper, lambda_baseline),
            "recommendation": _recommendation(preset, cname, tier, crowd),
        })

    # Ensure demo headline (RCB) appears on Chinnaswamy corridor when presets match date
    if not out_warnings:
        for preset in INJECT_PRESETS:
            cid = int(preset["corridor_id"])
            lambda_upper = _lambda_upper(ctx, date, shift_internal, cid)
            if lambda_upper <= 0:
                continue
            cname = names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"
            preset_id = str(preset["id"])
            tmpl = _SIGNAL_TEMPLATES.get(preset_id, {})
            crowd = int(tmpl.get("crowd", 30_000))
            score = min(0.95, 0.5 + float(preset["magnitude"]) * 0.12)
            tier = _tier(score)
            out_warnings.append({
                "id": f"surge-{date}-{shift_internal}-{cid}-preset",
                "event_name": str(preset["label"]),
                "venue_corridor": cid,
                "venue_name": cname,
                "event_date": date,
                "expected_crowd": crowd,
                "risk_score": round(score, 3),
                "tier": tier,
                "signals": _build_signals(
                    preset_id,
                    lambda_upper,
                    _median_lambda(ctx, cid),
                ),
                "recommendation": _recommendation(preset, cname, tier, crowd),
            })

    out_warnings.sort(key=lambda w: w["risk_score"], reverse=True)
    result = {
        "warnings": out_warnings,
        "date": date,
        "shift": int(shift_internal),
        "mode": "event-metadata",
        "proposal": True,
    }
    ctx.cache.set(key, result, ttl=600)
    return result