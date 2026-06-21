"""Forecast service — thin read over ``forecast.parquet`` (held in AppCtx).

Filters rows for one (date, internal shift). ``conf`` = the model's nominal
interval coverage: prefer the held-out PICP from ``metrics.json`` (``picp_0.90``),
else fall back to the conformal target 0.90.
"""
from __future__ import annotations

from typing import Any

from backend.data.cache import cache_key
from backend.util import resolve_date, shift_to_internal


def _conf_level(ctx) -> float | None:
    m = ctx.metrics or {}
    val = m.get("picp_0.90")
    try:
        if val is not None and val == val:  # not NaN
            return float(val)
    except (TypeError, ValueError):
        pass
    return 0.90  # conformal alpha=0.1 target


def get_forecast(ctx, date: str | None, shift: int) -> list[dict[str, Any]]:
    """Return ``[{corridor_id, lambda_point, lambda_upper, conf, basis}]``.

    ``date`` resolved via :func:`resolve_date`; ``shift`` (API 1/2/3) mapped to
    internal 0/1/2. Cached on (date, internal shift).
    """
    sid = shift_to_internal(shift)
    rdate = resolve_date(ctx, date)

    key = cache_key("forecast", date=rdate, shift_id=sid)
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    conf = _conf_level(ctx)
    rows: list[dict[str, Any]] = []
    fc = ctx.forecast
    if fc is not None:
        sub = fc[(fc["date"] == rdate) & (fc["shift_id"] == sid)]
        for r in sub.sort_values("corridor_id").itertuples():
            rows.append({
                "corridor_id": int(r.corridor_id),
                "lambda_point": float(r.lambda_point),
                "lambda_upper": float(r.lambda_upper),
                "conf": conf,
                "basis": "LEARNED",
            })

    ctx.cache.set(key, rows, ttl=300)
    return rows
