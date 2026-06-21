"""Staffing service — thin read over ``staffing.parquet`` (held in AppCtx).

Maps parquet columns to the API contract and derives ``p_wait`` honestly from
the SAME queueing model the producer used (``src.optimize.erlang_c``):
    officers     = c_required
    utilization  = q  (offered load / servers)
    p_wait       = erlang_c(c_required, a_offered)   # P(wait>0)
No queueing logic is re-implemented here — we call the ml/ function.

Note: ``staffing.parquet`` is per corridor x shift only (not per date). The
``date`` param is accepted for API symmetry/validation but does not filter rows.
"""
from __future__ import annotations

from typing import Any

import backend  # noqa: F401 - path bootstrap
from backend.data.cache import cache_key
from backend.util import resolve_date, shift_to_internal


def _erlang_c(c: int, a: float) -> float | None:
    try:
        from src import optimize as OPT
        return float(OPT.erlang_c(int(c), float(a)))
    except Exception:  # noqa: BLE001
        return None


def get_staffing(ctx, date: str | None, shift: int) -> list[dict[str, Any]]:
    """Return staffing rows for one internal shift. Cached on shift id."""
    sid = shift_to_internal(shift)
    # validate the date even though staffing is date-independent (consistent 422s)
    resolve_date(ctx, date)

    key = cache_key("staffing", shift_id=sid)
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    rows: list[dict[str, Any]] = []
    st = ctx.staffing
    if st is not None:
        sub = st[st["shift_id"] == sid]
        for r in sub.sort_values("corridor_id").itertuples():
            a = float(r.a_offered)
            c = int(r.c_required)
            rows.append({
                "corridor_id": int(r.corridor_id),
                "shift_id": sid,
                "officers": c,
                "a_offered": a,
                "utilization": float(r.q),
                "p_wait": _erlang_c(c, a),
                "basis": "PRESCRIBED",
            })

    ctx.cache.set(key, rows, ttl=300)
    return rows
