"""Diversion service — precomputed lookup OR live re-plan.

Two paths, both PRESCRIBED (rule-based, never learned):
  * Fast path: return the precomputed entry from ``diversions.json`` (loaded into
    ``ctx.diversions``) keyed by the closed corridor.
  * Live path: when a custom (src,dst) is given OR no precomputed entry exists,
    build the corridor graph (``src.diversion.build_corridor_graph`` using the
    real tt matrix) and call ``plan_diversion`` + ``barricade_spec`` +
    ``preempt_list``.

Also exposes the ``precompute.close_corridor`` re-solve (KPIs of closing a hub)
for callers that want the optimization impact, but the default /divert response
is the route + barricade + preempt bill.
"""
from __future__ import annotations

import numpy as np

from src import diversion as DIV

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key


def _precomputed(ctx: AppCtx, closed: int) -> dict | None:
    entry = (ctx.diversions or {}).get(str(int(closed)))
    if not entry:
        return None
    out = {
        "closed_corridor": int(closed),
        "primary": [int(x) for x in entry.get("primary", [])],
        "alt": [int(x) for x in entry.get("alt", [])],
        "barricade": entry.get("barricade", {}),
        "preempt": [int(x) for x in entry.get("preempt", [])],
        "src": entry.get("src"),
        "dst": entry.get("dst"),
        "stretch_min": entry.get("stretch_min"),
        "source": "precomputed",
        "basis": "PRESCRIBED (rule-based detour + IRC SP:55)",
        "proposal": True,
    }
    return out


def _priority_for(ctx: AppCtx, closed: int) -> int:
    """Closure priority from the corridor's forecast-risk rank (1 = highest)."""
    fc = ctx.forecast
    if fc is None or "lambda_upper" not in fc.columns:
        return 3
    risk = fc.groupby("corridor_id")["lambda_upper"].mean().sort_values(ascending=False)
    rank = {int(c): i for i, c in enumerate(risk.index.tolist())}
    return int(min(3, 1 + rank.get(int(closed), 2) // 2))


def _live(ctx: AppCtx, closed: int, src: int | None, dst: int | None) -> dict:
    """Build a fresh detour with the real tt matrix (no artifact dependency loop)."""
    corridors = ctx.corridors
    pc = ctx.pc_ctx or {}
    tt = pc.get("tt")
    speed = float(ctx.cfg.speed_kmph)

    G = DIV.build_corridor_graph(
        corridors, tt=(np.asarray(tt) if tt is not None else None), speed_kmph=speed
    )
    if src is None or dst is None:
        s, d = DIV._choose_src_dst(corridors, int(closed))
        src = src if src is not None else s
        dst = dst if dst is not None else d

    plan = DIV.plan_diversion(G, int(closed), int(src), int(dst), k=3)
    priority = _priority_for(ctx, closed)
    spec = DIV.barricade_spec(int(closed), priority)
    route = plan["primary"] if plan["primary"] else [int(src), int(dst)]
    preempt = DIV.preempt_list(route, int(closed))

    return {
        "closed_corridor": int(closed),
        "primary": plan["primary"],
        "alt": plan["alt"],
        "barricade": spec,
        "preempt": preempt,
        "src": int(src),
        "dst": int(dst),
        "stretch_min": plan.get("stretch_min"),
        "source": "computed",
        "basis": "PRESCRIBED (rule-based detour + IRC SP:55)",
        "proposal": True,
    }


def divert(ctx: AppCtx, closed: int, src: int | None = None,
           dst: int | None = None) -> dict:
    """Return a diversion plan for ``closed``. BLOCKING (graph + shortest path).

    Precomputed entry is used only when no custom (src,dst) is requested.
    """
    key = cache_key("divert", closed=int(closed),
                    src=(int(src) if src is not None else None),
                    dst=(int(dst) if dst is not None else None))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    out = None
    if src is None and dst is None:
        out = _precomputed(ctx, closed)
    if out is None:
        out = _live(ctx, closed, src, dst)

    ctx.cache.set(key, out, ttl=900)
    return out
