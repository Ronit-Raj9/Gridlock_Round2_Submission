"""Diversion routing + IRC SP:55 barricade specs + signal-preempt lists.

This is the PRESCRIBED "divert / barricade" layer of Praharī. It is rule-based,
not learned: given the corridor topology and a closure, it returns a primary
detour, one penalty-diversified alternate, a barricade bill-of-materials grounded
in IRC SP:55, and a signal-preemption recommendation along the route.

Design choices (see IMPLEMENTATION_PLAN.md §8, AGENT_BUILD_PLAN.md §8):
  * Corridor graph nodes  = the 21 corridor centroids (corridors.csv row order).
  * Edge weights          = HAVERSINE travel-time minutes (km / speed * 60),
                            computed inline so this module never depends on
                            artifacts/tt_matrix.npy (produced in parallel by the
                            optimize layer). An optional precomputed `tt` matrix
                            may be supplied to override the haversine weights.
  * Adjacency             = directed k-nearest-neighbours (k=3), networkx DiGraph.
  * plan_diversion        = nx.shortest_path on G minus the closed node's edges,
                            plus ONE penalty alternate (used edges * 1.4, re-run)
                            per the Abraham-et-al. penalty-diversify heuristic.
  * barricade_spec        = IRC SP:55 work-zone zones + traffic-control devices,
                            scaled by closure priority. basis = "IRC SP:55".

Public API (AGENT_BUILD_PLAN.md §3):
    build_corridor_graph(corridors, tt=None) -> nx.DiGraph
    plan_diversion(G, closed, src, dst, k=3) -> dict
    barricade_spec(corridor, priority) -> dict

Running this module as a script writes artifacts/diversions.json for the demo
corridors (top-incident corridors by forecast mean lambda_upper, plus any that
name-match config.KNOWN_CHOKEPOINTS), honouring the diversions.json contract:
    {str(corridor_id): {primary:[ids], alt:[ids], barricade:{...}, preempt:[ids]}}
"""
from __future__ import annotations

import json
import math
from typing import Optional

import networkx as nx
import numpy as np
import pandas as pd

from src.config import PATHS, KNOWN_CHOKEPOINTS, Cfg
from src import contracts as C

EARTH_RADIUS_KM = 6371.0088


# --------------------------------------------------------------------------- #
# Geometry
# --------------------------------------------------------------------------- #
def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres between two (lat, lon) points."""
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlmb = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlmb / 2.0) ** 2
    return float(2.0 * EARTH_RADIUS_KM * math.asin(math.sqrt(a)))


def haversine_minutes(lat1: float, lon1: float, lat2: float, lon2: float,
                      speed_kmph: float = 20.0) -> float:
    """Travel-time minutes for the great-circle distance at `speed_kmph`."""
    return haversine_km(lat1, lon1, lat2, lon2) / float(speed_kmph) * 60.0


# --------------------------------------------------------------------------- #
# Graph construction
# --------------------------------------------------------------------------- #
def build_corridor_graph(corridors: pd.DataFrame,
                         tt: Optional[np.ndarray] = None,
                         k: int = 3,
                         speed_kmph: float = 20.0) -> nx.DiGraph:
    """Build the directed corridor adjacency graph.

    Parameters
    ----------
    corridors : DataFrame with at least corridor_id, name, lat, lon (the
        artifacts/corridors.csv contract; row order = matrix index order).
    tt : optional (n, n) travel-time-minutes matrix aligned to corridors row
        order. When None (default), edge weights are computed inline from the
        haversine distance so this module is independent of tt_matrix.npy.
    k : number of nearest neighbours each node connects to (directed).
    speed_kmph : haversine speed assumption when `tt` is None.

    Returns
    -------
    nx.DiGraph whose nodes are corridor_id (int) carrying name/lat/lon/zone/
    police_station attributes, and whose edges carry weight (minutes) and km.
    """
    C.check_cols(corridors, ["corridor_id", "name", "lat", "lon"], "corridors")
    df = corridors.reset_index(drop=True)
    ids = df["corridor_id"].astype(int).tolist()
    lats = df["lat"].astype(float).to_numpy()
    lons = df["lon"].astype(float).to_numpy()
    n = len(df)

    G = nx.DiGraph()
    for _, row in df.iterrows():
        G.add_node(
            int(row["corridor_id"]),
            name=str(row["name"]),
            lat=float(row["lat"]),
            lon=float(row["lon"]),
            zone=str(row.get("zone", "")),
            police_station=str(row.get("police_station", "")),
        )

    # Pairwise minutes (precomputed tt overrides haversine).
    mins = np.full((n, n), np.inf)
    for i in range(n):
        for j in range(n):
            if i == j:
                continue
            if tt is not None:
                mins[i, j] = float(tt[i, j])
            else:
                mins[i, j] = haversine_minutes(lats[i], lons[i], lats[j], lons[j], speed_kmph)

    kk = max(1, min(k, n - 1))
    for i in range(n):
        order = np.argsort(mins[i])
        added = 0
        for j in order:
            if j == i or not np.isfinite(mins[i, j]):
                continue
            km = (mins[i, j] * speed_kmph / 60.0) if tt is None else float("nan")
            w = float(mins[i, j])
            # Mutual k-NN: add both directions so the directed graph is strongly
            # connected (a one-way k-NN graph leaves peripheral corridors with
            # in-degree 0 and therefore unreachable as detour destinations).
            G.add_edge(ids[i], ids[j], weight=w, km=float(km))
            G.add_edge(ids[j], ids[i], weight=w, km=float(km))
            added += 1
            if added >= kk:
                break
    return G


# --------------------------------------------------------------------------- #
# Diversion planning
# --------------------------------------------------------------------------- #
def _path_minutes(G: nx.DiGraph, path: list) -> float:
    return float(sum(G[u][v]["weight"] for u, v in zip(path[:-1], path[1:])))


def _shortest(G: nx.DiGraph, src: int, dst: int) -> Optional[list]:
    try:
        return nx.shortest_path(G, src, dst, weight="weight")
    except (nx.NetworkXNoPath, nx.NodeNotFound):
        return None


def plan_diversion(G: nx.DiGraph, closed_corridor: int, src: int, dst: int,
                   k: int = 3, penalty: float = 1.4) -> dict:
    """Plan a detour around a closed corridor.

    Strategy (MVP per §8): remove the closed corridor's edges, take the primary
    nx.shortest_path, then produce ONE penalty-diversified alternate by inflating
    the weights of the edges the primary route used (* `penalty`) and re-running
    the shortest path. The alternate is kept only if it is distinct from the
    primary; otherwise `alt` is empty.

    Parameters
    ----------
    G : corridor DiGraph from build_corridor_graph.
    closed_corridor : corridor_id that is closed (its node/edges are removed).
    src, dst : origin and destination corridor_ids for the detour.
    k : retained for API compatibility (number of route candidates desired).
    penalty : multiplier applied to primary edges to diversify the alternate.

    Returns
    -------
    dict {primary:[ids], alt:[ids], stretch_min:{primary,alt}}
    """
    H = G.copy()
    if closed_corridor in H and closed_corridor not in (src, dst):
        H.remove_node(closed_corridor)

    primary = _shortest(H, src, dst)
    if primary is None:
        return {"primary": [], "alt": [], "stretch_min": {"primary": None, "alt": None}}

    # Penalty-diversify for ONE alternate (inflate primary edges, re-run).
    P = H.copy()
    for u, v in zip(primary[:-1], primary[1:]):
        if P.has_edge(u, v):
            P[u][v]["weight"] *= penalty
    alt_candidate = _shortest(P, src, dst)
    alt = alt_candidate if (alt_candidate is not None and alt_candidate != primary) else []

    # Fallback: if the penalty method collapsed back onto the primary, take the
    # 2nd loopless path (Yen via shortest_simple_paths) as the alternate.
    if not alt:
        try:
            for cand in nx.shortest_simple_paths(H, src, dst, weight="weight"):
                if cand != primary:
                    alt = cand
                    break
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            alt = []

    return {
        "primary": [int(x) for x in primary],
        "alt": [int(x) for x in alt],
        "stretch_min": {
            "primary": round(_path_minutes(G, primary), 2),
            "alt": (round(_path_minutes(G, alt), 2) if alt else None),
        },
    }


# --------------------------------------------------------------------------- #
# IRC SP:55 barricade specification
# --------------------------------------------------------------------------- #
# IRC SP:55-2014 "Guidelines on Traffic Management in Work Zones": a work zone is
# laid out as five longitudinal zones, and equipped with channelising / warning
# devices. We emit a per-closure bill-of-materials scaled by closure priority.
IRC_ZONES = ["advance_warning", "taper", "buffer", "work", "termination"]

# Per-priority device multiplier (priority 1 = highest / most resourced).
_PRIORITY_SCALE = {1: 2.0, 2: 1.5, 3: 1.0, 4: 0.75, 5: 0.5}


def _priority_scale(priority) -> float:
    try:
        p = int(priority)
    except (TypeError, ValueError):
        return 1.0
    return _PRIORITY_SCALE.get(p, 1.0)


def barricade_spec(corridor, priority: int = 3) -> dict:
    """IRC SP:55 work-zone barricade bill-of-materials for a closure.

    Parameters
    ----------
    corridor : corridor_id (or any label) the spec is for; echoed back.
    priority : closure priority (1 highest). Device counts scale with priority.

    Returns
    -------
    dict with basis, corridor, priority, the five IRC SP:55 zones, and integer
    device counts {type_III, cones, drums, signs, flagmen, night_lanterns}.
    """
    s = _priority_scale(priority)
    devices = {
        "type_III": int(round(4 * s)),       # type III barricades (full-width, striped)
        "cones": int(round(12 * s)),         # traffic cones along taper/buffer
        "drums": int(round(6 * s)),          # channelising drums
        "signs": int(round(5 * s)),          # advance-warning + regulatory signs
        "flagmen": int(round(2 * s)),        # flagmen at advance-warning + taper
        "night_lanterns": int(round(8 * s)),  # blinkers / night lanterns on devices
    }
    return {
        "basis": "IRC SP:55",
        "corridor": (int(corridor) if isinstance(corridor, (int, np.integer)) else corridor),
        "priority": int(priority) if str(priority).lstrip("-").isdigit() else priority,
        "zones": list(IRC_ZONES),
        "devices": devices,
    }


# --------------------------------------------------------------------------- #
# Signal preemption
# --------------------------------------------------------------------------- #
def preempt_list(route: list, closed_corridor: int) -> list:
    """Signal-preemption recommendation: the interior corridors of the detour
    route (those that carry diverted flow and therefore want a green-corridor
    bias). Excludes the route endpoints and the closed corridor itself.
    """
    interior = [int(c) for c in route[1:-1] if int(c) != int(closed_corridor)]
    return interior


# --------------------------------------------------------------------------- #
# Demo-corridor selection + artifact writer
# --------------------------------------------------------------------------- #
def _name_matches_chokepoint(name: str) -> bool:
    nm = str(name).lower()
    return any(ck.lower() in nm or nm in ck.lower() for ck in KNOWN_CHOKEPOINTS)


def select_demo_corridors(corridors: pd.DataFrame, forecast: pd.DataFrame,
                          top_n: int = 5) -> list:
    """Demo corridors = top-N by forecast mean lambda_upper, unioned with any
    corridor whose name matches a config.KNOWN_CHOKEPOINTS entry.
    """
    risk = (forecast.groupby("corridor_id")["lambda_upper"].mean()
            .sort_values(ascending=False))
    top = [int(c) for c in risk.head(top_n).index.tolist()]
    matched = [int(r["corridor_id"]) for _, r in corridors.iterrows()
               if _name_matches_chokepoint(r["name"])]
    # preserve risk order, append name-matches not already present
    out = list(dict.fromkeys(top + matched))
    return out


def _bearing(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Initial compass bearing (degrees) from point 1 to point 2."""
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dl = math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360.0) % 360.0


def _choose_src_dst(corridors: pd.DataFrame, closed: int) -> tuple[int, int]:
    """Choose a detour origin/destination pair that straddles the closed
    corridor: the nearest neighbour as the destination, then the nearest
    neighbour whose bearing is most nearly opposite (so traffic genuinely had to
    cross the closed corridor and the detour is non-trivial).
    """
    row = corridors.set_index("corridor_id").loc[closed]
    clat, clon = float(row["lat"]), float(row["lon"])
    others = []
    for _, r in corridors.iterrows():
        cid = int(r["corridor_id"])
        if cid == closed:
            continue
        d = haversine_km(clat, clon, float(r["lat"]), float(r["lon"]))
        b = _bearing(clat, clon, float(r["lat"]), float(r["lon"]))
        others.append((d, cid, b))
    if not others:
        return closed, closed
    others.sort()
    _, dst, dst_b = others[0]
    # src = neighbour whose bearing is closest to opposite (180 deg) of dst,
    # tie-broken by proximity.
    def opp_score(item):
        _, cid, b = item
        diff = abs(((b - dst_b + 180.0) % 360.0) - 180.0)  # 0 = opposite
        return (-diff, item[0])  # most-opposite first, then nearest
    cand = [o for o in others if o[1] != dst]
    src = min(cand, key=opp_score)[1] if cand else dst
    return int(src), int(dst)


def build_diversions(cfg: Cfg, top_n: int = 5) -> dict:
    """Build the diversions.json payload for the demo corridors and return it.

    For each demo corridor we treat the corridor as closed and route around it
    from one nearby corridor to another, emit the barricade spec (priority from
    the corridor's risk rank), and a signal-preempt list along the primary route.
    """
    corridors = pd.read_csv(PATHS["corridors"])
    forecast = pd.read_parquet(PATHS["forecast"])

    risk = (forecast.groupby("corridor_id")["lambda_upper"].mean()
            .sort_values(ascending=False))
    rank = {int(c): i for i, c in enumerate(risk.index.tolist())}

    G = build_corridor_graph(corridors, tt=None,
                             speed_kmph=cfg.speed_kmph)
    demo = select_demo_corridors(corridors, forecast, top_n=top_n)

    out: dict[str, dict] = {}
    for closed in demo:
        src, dst = _choose_src_dst(corridors, closed)
        plan = plan_diversion(G, closed, src, dst, k=3)
        # priority: top-risk corridors get priority 1, then 2, 3 (cap at 3).
        priority = min(3, 1 + rank.get(closed, 2) // 2)
        spec = barricade_spec(closed, priority)
        route = plan["primary"] if plan["primary"] else [src, dst]
        out[str(closed)] = {
            "primary": plan["primary"],
            "alt": plan["alt"],
            "barricade": spec,
            "preempt": preempt_list(route, closed),
            "src": int(src),
            "dst": int(dst),
            "stretch_min": plan["stretch_min"],
        }
    return out


def write_diversions(cfg: Cfg | None = None, top_n: int = 5) -> dict:
    """Compute and write artifacts/diversions.json; return the payload."""
    cfg = cfg or Cfg()
    payload = build_diversions(cfg, top_n=top_n)
    with open(PATHS["diversions"], "w") as f:
        json.dump(payload, f, indent=2)
    return payload


if __name__ == "__main__":
    pay = write_diversions(Cfg())
    n_ok = sum(1 for v in pay.values()
               if v["primary"] and "barricade" in v and "preempt" in v)
    print(f"[diversion] wrote {len(pay)} demo corridors -> {PATHS['diversions']}")
    for cid, v in pay.items():
        print(f"  corridor {cid}: primary={v['primary']} alt={v['alt']} "
              f"preempt={v['preempt']} priority={v['barricade']['priority']}")
    print(f"[diversion] corridors with primary+alt+barricade+preempt: {n_ok}")
