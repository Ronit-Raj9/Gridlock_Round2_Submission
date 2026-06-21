"""Bandobast (planned-event force) order assembly."""
from __future__ import annotations

from backend import precompute
from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services import divert_svc
from backend.services.optimize_svc import demand_for


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def order_text(plan: dict) -> str:
    """Template bandobast order draft (HITL — officer approves/edits)."""
    mp = plan.get("manpower") or {}
    officers = int(plan.get("officers_needed") or mp.get("total_officers") or 0)
    venue = plan.get("venue_name") or f"Corridor {plan.get('venue_corridor', '')}"
    event = plan.get("event_type") or "planned event"
    crowd = int(plan.get("expected_crowd") or 0)
    date = plan.get("date") or ""
    shift = int(plan.get("shift") or 0)
    shift_label = f"S{shift + 1}"

    divert = plan.get("diversion") or {}
    primary = divert.get("primary") or []
    alt = divert.get("alt") or []
    names = plan.get("_corridor_names") or {}
    primary_names = [
        names.get(c) or names.get(str(c)) or f"Corridor {c}" for c in primary[:5]
    ]
    alt_names = [
        names.get(c) or names.get(str(c)) or f"Corridor {c}" for c in alt[:5]
    ]

    barricade = plan.get("barricade") or {}
    devices = barricade.get("devices") or barricade
    device_str = ", ".join(
        f"{k}×{v}" for k, v in devices.items() if isinstance(v, (int, float))
    ) or "per IRC SP:55 spec"

    return f"""BANDOBAST ORDER — {date} · Shift {shift_label}
Event: {event} at {venue}
Expected crowd: {crowd:,}

MANPOWER
• {officers} officers total
• Staging on venue: {mp.get('staging_on_venue', '—')}
• Perimeter: {mp.get('perimeter', '—')} · Traffic control: {mp.get('traffic_control', '—')} · Reserve: {mp.get('reserve', '—')}

BARRICADE (IRC SP:55)
• Zones: advance warning → taper → buffer → work → termination
• Devices: {device_str}

DIVERSION
• Primary: {' → '.join(primary_names) if primary_names else '—'}
• Alternate: {', '.join(alt_names) if alt_names else '—'}

STAGING
• Medical: {plan.get('medical_notes', 'Triage + ambulance standby at venue ring')}
• Exit: {plan.get('exit_notes', 'Staggered dispersal via primary diversion route')}

Coverage {float(plan.get('coverage_pct') or 0):.1f}% · Response {plan.get('exp_resp_min') or '—'} min
(Proposal — requires ACP/DCP approval.)"""


def plan(
    ctx: AppCtx,
    event_type: str,
    venue_corridor: int,
    expected_crowd: int,
    date: str,
    shift_internal: int,
    p: int | None = None,
) -> dict:
    """Inject planned event at venue + diversion plan → bandobast order JSON."""
    budget = int(p) if p is not None else int(ctx.cfg.p_units)
    officers_needed = max(50, int(expected_crowd) // 500)

    key = cache_key(
        "bandobast", date=date, shift=int(shift_internal),
        venue=int(venue_corridor), crowd=int(expected_crowd),
        event=event_type, p=budget,
    )
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    demand = demand_for(ctx, date, shift_internal, robust=True)
    inj = precompute.inject_planned_event(
        demand, ctx.pc_ctx, int(venue_corridor), budget, spike_to=None,
    )
    divert = divert_svc.divert(ctx, int(venue_corridor))
    names = _names(ctx)
    vname = names.get(int(venue_corridor)) or names.get(str(venue_corridor)) or f"Corridor {venue_corridor}"

    placement = {str(k): int(v) for k, v in (inj.get("placement") or {}).items()}
    staging_units = int(placement.get(str(venue_corridor), 0))

    out = {
        "event_type": event_type,
        "venue_corridor": int(venue_corridor),
        "venue_name": vname,
        "expected_crowd": int(expected_crowd),
        "date": date,
        "shift": int(shift_internal),
        "officers_needed": officers_needed,
        "manpower": {
            "total_officers": officers_needed,
            "staging_on_venue": staging_units,
            "perimeter": max(12, officers_needed // 4),
            "traffic_control": max(8, officers_needed // 6),
            "reserve": max(6, officers_needed // 8),
        },
        "barricade": divert.get("barricade") or {},
        "diversion": {
            "primary": divert.get("primary", []),
            "alt": divert.get("alt", []),
            "preempt": divert.get("preempt", []),
            "barricade": divert.get("barricade", {}),
            "source": divert.get("source", "precomputed"),
        },
        "staging_placement": placement,
        "coverage_pct": float(inj.get("coverage_pct") or 0.0),
        "exp_resp_min": float(inj["exp_resp_min"]) if inj.get("exp_resp_min") is not None else None,
        "spike_to": float(inj.get("spike_to") or 0.0),
        "medical_notes": (
            f"Stage one ambulance at {vname}; designate casualty collection point "
            "200 m from main crowd line; keep ORR access lane clear."
        ),
        "exit_notes": (
            f"Stagger dispersal via primary diversion route; hold secondary "
            f"({', '.join(str(x) for x in (divert.get('alt') or [])[:3]) or 'alternate corridors'}) "
            "for overflow; no full corridor closure until crowd < 30%."
        ),
        "proposal": True,
        "basis": "LEARNED+PRESCRIBED",
        "_corridor_names": names,
    }
    out["order_text"] = order_text(out)
    del out["_corridor_names"]
    ctx.cache.set(key, out, ttl=600)
    return out