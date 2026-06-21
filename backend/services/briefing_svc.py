"""Briefing service — assemble alloc_json for (date,shift), call make_briefing.

Prefers the precomputed frame's briefing (``frames.pkl``) when present at the
default budget; otherwise builds ``alloc_json`` via
``precompute.briefing_payload`` from the allocation parquet (or a fresh solve) and
calls ``src.briefing.make_briefing(alloc_json, use_llm)``.

Template fallback is automatic inside make_briefing when ``use_llm`` is False or
the LLM path fails grounding -> always returns grounded text offline.
"""
from __future__ import annotations

import numpy as np

from src import briefing as BRIEF

from backend import precompute
from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services.optimize_svc import demand_for, _n


def _frame_briefing(ctx: AppCtx, date: str, shift_internal: int) -> dict | None:
    """Return the precomputed briefing for (date,shift) at the default budget."""
    frames = (ctx.frames or {}).get("frames", {})
    meta = (ctx.frames or {}).get("meta", {})
    if not frames:
        return None
    p = int(meta.get("default_p", ctx.cfg.p_units))
    key = (str(date), int(shift_internal), int(p))
    fv = frames.get(key)
    if not fv or "briefing" not in fv:
        return None
    b = fv["briefing"]
    return {
        "summary_text": b.get("summary_text", ""),
        "orders": b.get("orders", []),
        "grounded": bool(b.get("grounded", True)),
        "mode": "template",
        "date": str(date),
        "shift": int(shift_internal),
    }


def _alloc_json_from_parquet(ctx: AppCtx, date: str, shift_internal: int) -> dict | None:
    """Build alloc_json from allocation.parquet rows for (date,shift)."""
    alloc = ctx.allocation
    if alloc is None:
        return None
    sub = alloc[(alloc["date"] == date) & (alloc["shift_id"] == int(shift_internal))]
    if sub.empty:
        return None
    pc = ctx.pc_ctx or {}
    names = pc.get("names", {})
    risk_vec = demand_for(ctx, date, shift_internal, robust=True)
    risk = {int(i): float(risk_vec[i]) for i in range(len(risk_vec))}
    placement = {int(r.corridor_id): int(r.units) for r in sub.itertuples() if int(r.units) > 0}
    exp_resp = {int(r.corridor_id): (float(r.exp_resp_min) if r.exp_resp_min is not None else None)
                for r in sub.itertuples()}
    covered = {int(r.corridor_id): bool(r.covered) for r in sub.itertuples()}
    cov_pct = float((sub["covered"].astype(float) * risk_vec[sub["corridor_id"].to_numpy()]).sum()
                    / (risk_vec.sum() or 1.0) * 100.0)
    summ = ctx.alloc_summary or {}
    payload = {
        "risk": risk,
        "placement": placement,
        "exp_resp": exp_resp,
        "covered": covered,
        "names": names,
        "coverage_pct": cov_pct,
        "exp_resp_min": summ.get("exp_resp_min"),
        "diversions": ctx.diversions or {},
        "date": str(date),
        "shift_label": _shift_label(shift_internal),
    }
    return payload


def _shift_label(shift_internal: int) -> str:
    from src.config import SHIFT_LABELS
    return SHIFT_LABELS.get(int(shift_internal), f"shift {shift_internal}")


def _alloc_json_fresh(ctx: AppCtx, date: str, shift_internal: int) -> dict:
    """Last resort: solve fresh + assemble alloc_json via precompute.briefing_payload."""
    pc = ctx.pc_ctx or {}
    p = int(ctx.cfg.p_units)
    demand = demand_for(ctx, date, shift_internal, robust=True)
    sol = precompute.solve_placement(demand, pc, p)
    base = precompute.baseline_no_action(demand, pc, p)
    return precompute.briefing_payload(demand, sol, pc, date, int(shift_internal), baseline=base)


def briefing(ctx: AppCtx, date: str, shift_internal: int, use_llm: bool) -> dict:
    """Return a grounded shift briefing for (date,shift). BLOCKING in fresh path."""
    key = cache_key("briefing", date=date, shift=int(shift_internal), llm=bool(use_llm))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    # 1) precomputed frame briefing (only when LLM not requested -> frames are template)
    if not use_llm:
        fb = _frame_briefing(ctx, date, shift_internal)
        if fb is not None:
            ctx.cache.set(key, fb, ttl=600)
            return fb

    # 2) build alloc_json (parquet first, fresh solve fallback) -> make_briefing
    alloc_json = _alloc_json_from_parquet(ctx, date, shift_internal)
    if alloc_json is None:
        alloc_json = _alloc_json_fresh(ctx, date, shift_internal)

    res = BRIEF.make_briefing(alloc_json, use_llm=use_llm)
    out = {
        "summary_text": res["summary_text"],
        "orders": res["orders"],
        "grounded": bool(res["grounded"]),
        "mode": "llm" if (use_llm and _looks_llm(res)) else "template",
        "date": str(date),
        "shift": int(shift_internal),
    }
    ctx.cache.set(key, out, ttl=600)
    return out


def _looks_llm(res: dict) -> bool:
    # make_briefing returns the same shape for both; we cannot tell for certain.
    # Conservatively report "llm" only when enable_llm asked AND text lacks the
    # exact deterministic header (template always starts with "SHIFT BRIEFING").
    return not str(res.get("summary_text", "")).lstrip().startswith("SHIFT BRIEFING")
