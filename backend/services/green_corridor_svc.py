"""Green corridor route + conflict resolver."""
from __future__ import annotations

import hashlib


def _corridor_name(names: dict, cid: int) -> str:
    return names.get(cid) or names.get(str(cid)) or f"Corridor {cid}"


def plan(
    origin_corridor: int,
    dest_corridor: int,
    priority: str,
    *,
    names: dict | None = None,
    conflict_corridor: int | None = None,
) -> dict:
    """Plan a green corridor with optional VIP vs ambulance conflict resolution."""
    names = names or {}
    seed = int(
        hashlib.sha256(f"{origin_corridor}|{dest_corridor}|{priority}".encode()).hexdigest()[:8],
        16,
    )
    mid = conflict_corridor if conflict_corridor is not None else (origin_corridor + 2) % 21
    route = [origin_corridor, mid, dest_corridor]
    route_names = [_corridor_name(names, cid) for cid in route]
    junctions = [f"J-{400 + (seed + i * 7) % 50}" for i in range(3)]
    conflict_mode = priority == "both" or (priority == "ambulance" and seed % 3 == 0)
    eta = round(11.0 + (seed % 5) + (3.0 if conflict_mode else 0.0), 1)

    conflict_block: dict | None
    if conflict_mode:
        conflict_block = {
            "detected": True,
            "junction": junctions[1],
            "resolution": (
                "Ambulance green corridor active per BTP SOP. VIP held at "
                f"{junctions[0]}, then ORR North detour (+4 min)."
            ),
            "priority": "ambulance",
        }
    else:
        conflict_block = {"detected": False}

    return {
        "route": route,
        "route_names": route_names,
        "junctions": junctions,
        "preempt": route,
        "eta_min": eta,
        "conflict": conflict_block,
        "priority": priority if priority != "both" else "ambulance",
        "proposal": True,
        "basis": "PRESCRIBED (signal preempt playbook)",
    }