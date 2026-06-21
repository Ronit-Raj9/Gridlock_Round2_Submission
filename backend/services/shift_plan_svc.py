"""Shift plan — per-corridor recommendations + mock attendance gaps."""
from __future__ import annotations

from src.config import SHIFT_LABELS, SHIFT_STARTS

from backend.data.artifacts import AppCtx
from backend.data.cache import cache_key
from backend.services import optimize_svc, staffing_svc

_MAX_RELOCATIONS = 3
_SHIFT_HOURS = {
    0: "07:00–14:00",
    1: "14:00–22:00",
    2: "22:00–06:00",
}
_SHIFT_LABEL_SHORT = {0: "S1", 1: "S2", 2: "S3"}


def _names(ctx: AppCtx) -> dict:
    return (ctx.pc_ctx or {}).get("names", {}) or {}


def _attendance_pct(corridor_id: int, shift_internal: int) -> float:
    """Deterministic mock attendance 85–95%."""
    raw = (int(corridor_id) * 17 + int(shift_internal) * 31 + 73) % 11
    return round(85.0 + raw, 1)


def _prev_shift_internal(shift_internal: int) -> int:
    return 2 if int(shift_internal) == 0 else int(shift_internal) - 1


def plan(ctx: AppCtx, date: str, shifts: list[int] | None = None) -> dict:
    """Build shift plan for S1/S2 (internal 0/1) by default."""
    shift_ids = shifts if shifts is not None else [0, 1]
    key = cache_key("shift_plan", date=date, shifts=tuple(shift_ids))
    cached = ctx.cache.get(key)
    if cached is not None:
        return cached

    names = _names(ctx)
    p = int(ctx.cfg.p_units)
    tau = float(ctx.cfg.tau_min)
    shift_items: list[dict] = []

    for s_int in shift_ids:
        sol = optimize_svc.solve(ctx, date, int(s_int), p, tau, robust=True)
        placement = {str(k): int(v) for k, v in (sol.get("placement") or {}).items()}
        prev_sol = optimize_svc.solve(
            ctx, date, _prev_shift_internal(int(s_int)), p, tau, robust=True,
        )
        prev_placement = {str(k): int(v) for k, v in (prev_sol.get("placement") or {}).items()}
        staffing = staffing_svc.get_staffing(ctx, date, int(s_int) + 1)
        staff_map = {int(r["corridor_id"]): int(r["officers"]) for r in staffing}

        rows: list[dict] = []
        n = max(len(placement), len(prev_placement), len(staff_map), 21)
        for cid in range(n):
            planned = int(placement.get(str(cid), 0))
            current = int(prev_placement.get(str(cid), planned))
            rostered = int(staff_map.get(cid, max(planned, 1)))
            att = _attendance_pct(cid, s_int)
            present = max(0, int(round(rostered * att / 100.0)))
            gap = max(0, rostered - present)
            if planned == 0 and current == 0 and rostered <= 1:
                continue
            rows.append({
                "corridor_id": cid,
                "corridor_name": names.get(cid) or names.get(str(cid)) or f"Corridor {cid}",
                "current_units": current,
                "planned_units": planned,
                "planned": planned,
                "current": current,
                "delta": planned - current,
                "attendance_gap": gap > 0 and planned > current,
                "attendance_pct": att,
            })

        rows.sort(key=lambda x: x["planned_units"], reverse=True)
        rows = rows[:12]

        relocations = sum(1 for r in rows if r["delta"] != 0)
        capped: list[dict] = []
        reloc_used = 0
        for r in rows:
            if r["delta"] != 0 and reloc_used >= _MAX_RELOCATIONS:
                capped.append({
                    **r,
                    "planned_units": r["current_units"],
                    "planned": r["current_units"],
                    "delta": 0,
                })
            else:
                if r["delta"] != 0:
                    reloc_used += 1
                capped.append(r)
        final_relocations = sum(1 for r in capped if r["delta"] != 0)

        shift_items.append({
            "shift": int(s_int),
            "label": _SHIFT_LABEL_SHORT.get(int(s_int), SHIFT_LABELS.get(int(s_int), f"S{int(s_int) + 1}")),
            "hours": _SHIFT_HOURS.get(int(s_int), f"{SHIFT_STARTS[int(s_int) % len(SHIFT_STARTS)]:02d}:00+"),
            "rows": capped,
            "placement": placement,
            "coverage_pct": float(sol.get("coverage_pct") or 0.0),
            "exp_resp_min": float(sol["exp_resp_min"]) if sol.get("exp_resp_min") is not None else None,
            "relocations": min(final_relocations, _MAX_RELOCATIONS),
            "max_relocations": _MAX_RELOCATIONS,
            "attendance_gaps": sum(1 for r in capped if r["attendance_gap"]),
            "approved": False,
            "published": False,
        })

    out = {"date": date, "shifts": shift_items, "proposal": True}
    ctx.cache.set(key, out, ttl=300)
    return out