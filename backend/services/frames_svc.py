"""Frames service — thin read over precomputed ``frames.pkl`` (held in AppCtx).

frames.pkl = ``{"frames": dict[(date, shift_id, p)] -> frame, "meta": {...}}``.
Tuple keys aren't JSON-serializable, so for ``GET /frames?date`` we return a
grouping the frontend can index directly:

    {
      "date": "2024-03-04",
      "meta": {...},                         # demo_dates, shifts, p_values, default_p, ...
      "shifts": {
        "0": { "default_p": 8,
               "p": { "4": <frame>, "6": <frame>, "8": <frame>, ... } },
        "1": { ... }, "2": { ... }
      }
    }

Each ``<frame>`` is the exact precomputed dict (risk, placement, coverage_pct,
exp_resp_min, by_corridor, baseline_*, gini, diversions, briefing) — the replay
needs zero recompute. No solve logic here.
"""
from __future__ import annotations

from typing import Any

from backend.data.cache import cache_key
from backend.util import resolve_date


def get_frames(ctx, date: str | None) -> dict[str, Any]:
    """Return all frames for ``date``, grouped by shift then p. Cached on date."""
    rdate = resolve_date(ctx, date)

    key = cache_key("frames", date=rdate)
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    bundle = ctx.frames or {}
    frames = bundle.get("frames", {}) or {}
    meta = bundle.get("meta", {}) or {}
    default_p = meta.get("default_p")

    shifts: dict[str, Any] = {}
    for (d, sid, p), frame in frames.items():
        if str(d) != rdate:
            continue
        s_key = str(int(sid))
        bucket = shifts.setdefault(s_key, {"default_p": default_p, "p": {}})
        bucket["p"][str(int(p))] = frame

    out = {"date": rdate, "meta": meta, "shifts": shifts}
    ctx.cache.set(key, out, ttl=600)
    return out
