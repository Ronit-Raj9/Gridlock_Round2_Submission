"""Canonical Hawkes cascade-risk flags (shared by routers and voice Layer B)."""
from __future__ import annotations

from typing import Any

from backend.data.artifacts import AppCtx
from src.hawkes import cascade_flags


def enriched_flags(
    ctx: AppCtx,
    date: str,
    shift: int,
    names: dict,
) -> list[dict[str, Any]]:
    """Cascade risk flags — same computation as GET /hawkes."""
    fc = ctx.forecast
    flags: list[dict[str, Any]] = []
    if fc is not None and ctx.tt is not None:
        sub = fc[(fc["date"] == date) & (fc["shift_id"] == int(shift))]
        tau = float((ctx.pc_ctx or {}).get("tau_min") or ctx.cfg.tau_min)
        raw = cascade_flags(sub, ctx.tt, tau)
        for item in raw:
            cid = int(item["corridor_id"])
            risk = float(item["cascade_risk"])
            trig = item.get("trigger_corridor")
            flags.append({
                "corridor_id": cid,
                "corridor_name": names.get(cid) or names.get(str(cid)),
                "cascade_risk": risk,
                "trigger_corridor": int(trig) if trig is not None else None,
                "flag": risk >= 0.55,
            })
    return flags
