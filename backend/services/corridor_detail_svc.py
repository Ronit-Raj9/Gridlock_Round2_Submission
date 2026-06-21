"""Corridor detail — history sparkline, forecast curve, incidents, drivers."""
from __future__ import annotations

from src.config import SHIFT_STARTS

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services import alerts_svc, drivers_svc


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _forecast_curve(shift_internal: int, point: float, upper: float) -> list[dict]:
    """16-point intra-shift curve (synthetic band around the shift forecast)."""
    start = SHIFT_STARTS[int(shift_internal) % len(SHIFT_STARTS)]
    curve: list[dict] = []
    for i in range(16):
        h = (start + i) % 24
        boost = 1.15 if 8 <= i <= 12 else 1.0
        pt = point * boost
        up = upper * boost
        curve.append({
            "hour": f"{h:02d}:00",
            "lambda_point": round(pt, 4),
            "lambda_upper": round(up, 4),
        })
    return curve


def detail(ctx: AppCtx, corridor_id: int, date: str, shift_internal: int) -> dict:
    """Assemble corridor detail payload."""
    key = cache_key("corridor_detail", corridor_id=int(corridor_id),
                    date=date, shift=int(shift_internal))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    names = _names(ctx)
    cname = names.get(int(corridor_id)) or names.get(str(corridor_id))

    history: list[float] = []
    point: float | None = None
    upper: float | None = None

    fc = ctx.forecast
    if fc is not None:
        sub = fc[
            (fc["corridor_id"] == int(corridor_id))
            & (fc["shift_id"] == int(shift_internal))
        ].sort_values("date")
        if not sub.empty:
            last6 = sub.tail(6)
            history = [round(float(v), 4) for v in last6["lambda_point"].tolist()]
            row = sub[sub["date"] == date]
            if not row.empty:
                point = float(row.iloc[0]["lambda_point"])
                upper = float(row.iloc[0]["lambda_upper"])

    if point is None:
        point = history[-1] if history else 0.0
    if upper is None:
        upper = (point or 0.0) * 1.35

    incidents = alerts_svc.derive_incidents(ctx, date, shift_internal, max_n=20)
    recent = [i for i in incidents if int(i["corridor"]) == int(corridor_id)][:5]

    out = {
        "corridor_id": int(corridor_id),
        "corridor_name": cname,
        "date": date,
        "shift": int(shift_internal),
        "history": history,
        "forecast_curve": _forecast_curve(shift_internal, float(point), float(upper)),
        "recent_incidents": recent,
        "drivers": drivers_svc.top_drivers(date, shift_internal, int(corridor_id), k=3),
        "lambda_point": round(float(point), 4),
        "lambda_upper": round(float(upper), 4),
    }
    ctx.cache.set(key, out, ttl=300)
    return out