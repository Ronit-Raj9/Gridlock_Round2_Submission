"""Dataset-replay alert source (NOT a live feed).

Derives a deterministic incident sequence for a (date, shift) from the forecast /
frame risk vector: the highest-risk corridors become an ordered list of
``incident.new`` events, tiered by their predicted intensity. A matching KPI
snapshot (coverage / exp_resp / units / open) comes from the precomputed frame
(or the allocation summary). The SSE router walks this sequence on an accelerated
asyncio timer; ``/incidents`` returns the same list. Clearly labeled replay.

Canonical incident id convention (Layer A SSE, Layer B voice context, HITL ack/select):
    ``inc-{date}-{shift_internal}-{corridor_id}``

    - ``date``: ISO calendar date for the replay day (YYYY-MM-DD)
    - ``shift_internal``: 0, 1, or 2 (S1/S2/S3), **not** the API shift id (1/2/3)
    - ``corridor_id``: integer corridor index

    Example: ``inc-2024-03-04-1-7`` (date 2024-03-04, shift_internal 1, corridor 7)

F12 frontend note: converge SSE / on-screen incident ids on this convention via
``incidents_as_of`` (single source).
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np

from src.config import SHIFT_LABELS, SHIFT_STARTS

from backend.data.artifacts import AppCtx
from backend.schemas.incident import Incident
from backend.services.optimize_svc import demand_for, _n


def _parse_aware(ts: str) -> datetime:
    return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))


def _thresholds() -> tuple[float, float, float]:
    try:
        from backend.services import alert_settings_svc
        t = alert_settings_svc.get_settings().get("thresholds", {})
        return (
            float(t.get("critical", 6.0)),
            float(t.get("warning", 3.0)),
            float(t.get("watch", 1.5)),
        )
    except Exception:  # noqa: BLE001
        return 6.0, 3.0, 1.5


def _tier(risk: float) -> str | None:
    critical, warning, watch = _thresholds()
    if risk >= critical:
        return "critical"
    if risk >= warning:
        return "high"  # incident feed tier (maps to warning in alert.tier SSE)
    if risk >= watch:
        return "watch"
    return None


def _risk_vector(ctx: AppCtx, date: str, shift_internal: int) -> np.ndarray:
    """Prefer the frame risk (matches the dashboard); else forecast lambda_upper."""
    frames = (ctx.frames or {}).get("frames", {})
    meta = (ctx.frames or {}).get("meta", {})
    p = int(meta.get("default_p", ctx.cfg.p_units))
    fv = frames.get((str(date), int(shift_internal), int(p)))
    if fv and fv.get("risk"):
        n = _n(ctx)
        vec = np.zeros(n, dtype=float)
        for k, v in fv["risk"].items():
            i = int(k)
            if 0 <= i < n:
                vec[i] = float(v)
        return vec
    return demand_for(ctx, date, shift_internal, robust=True)


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _derive_incident_dicts(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    max_n: int = 12,
) -> list[dict]:
    """Ordered incident dicts (highest risk first). Deterministic derivation only."""
    risk = _risk_vector(ctx, date, shift_internal)
    names = _names(ctx)
    start_hour = SHIFT_STARTS[int(shift_internal) % len(SHIFT_STARTS)]
    try:
        base = datetime.fromisoformat(str(date)).replace(tzinfo=timezone.utc)
    except ValueError:
        base = datetime.now(timezone.utc)
    base = base + timedelta(hours=start_hour)

    ranked = sorted(
        ((int(i), float(risk[i])) for i in range(len(risk))),
        key=lambda t: t[1], reverse=True,
    )
    incidents: list[dict] = []
    slot = 0
    for cid, r in ranked:
        tier = _tier(r)
        if tier is None:
            continue
        ts = (base + timedelta(minutes=slot * 37)).isoformat()
        incidents.append({
            "id": f"inc-{date}-{shift_internal}-{cid}",
            "corridor": cid,
            "corridor_name": names.get(cid) or names.get(str(cid)),
            "type": "Unplanned Micro-Event",
            "tier": tier,
            "ts": ts,
            "risk": round(r, 2),
            "acked": False,
        })
        slot += 1
        if len(incidents) >= max_n:
            break
    return incidents


def filter_incidents_as_of(incidents: list[dict], as_of_t: str) -> list[dict]:
    """Drop incidents after ``as_of_t``; exclude missing/unparseable timestamps."""
    clock = _parse_aware(as_of_t)
    out: list[dict] = []
    for inc in incidents:
        ts = inc.get("ts")
        if not ts:
            continue
        try:
            if _parse_aware(str(ts)) <= clock:
                out.append(inc)
        except ValueError:
            continue
    return out


def incidents_as_of(
    ctx: AppCtx,
    date: str,
    shift_internal: int,
    as_of_t: str | None = None,
    max_n: int = 12,
) -> list[Incident]:
    """Single canonical incident list for replay, Layer B, and HITL ack/select."""
    raw = _derive_incident_dicts(ctx, date, shift_internal, max_n=max_n)
    if as_of_t:
        raw = filter_incidents_as_of(raw, as_of_t)
    return [Incident(**inc) for inc in raw]


def derive_incidents(ctx: AppCtx, date: str, shift_internal: int,
                     max_n: int = 12) -> list[dict]:
    """Ordered incident list (highest risk first) for replay. Deterministic.

    Back-compat wrapper around ``incidents_as_of`` (no replay-clock filter).
    """
    return [inc.model_dump() for inc in incidents_as_of(
        ctx, date, shift_internal, as_of_t=None, max_n=max_n,
    )]


def kpi_snapshot(ctx: AppCtx, date: str, shift_internal: int,
                 n_open: int | None = None) -> dict:
    """Coverage / exp_resp / units / open snapshot for the KPI event."""
    frames = (ctx.frames or {}).get("frames", {})
    meta = (ctx.frames or {}).get("meta", {})
    p = int(meta.get("default_p", ctx.cfg.p_units))
    fv = frames.get((str(date), int(shift_internal), int(p)))
    if fv:
        coverage = float(fv.get("coverage_pct") or 0.0)
        exp_resp = float(fv.get("exp_resp_min") or 0.0)
        units = int(sum(int(v) for v in (fv.get("placement") or {}).values()))
    else:
        summ = ctx.alloc_summary or {}
        coverage = float(summ.get("coverage_pct") or 0.0)
        exp_resp = float(summ.get("exp_resp_min") or 0.0)
        units = int(summ.get("p") or ctx.cfg.p_units)
    return {
        "coverage": round(coverage, 1),
        "exp_resp": round(exp_resp, 2),
        "units": units,
        "open": int(n_open) if n_open is not None else 0,
    }
