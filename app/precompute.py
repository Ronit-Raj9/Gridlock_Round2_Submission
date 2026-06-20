"""Pre-compute replay frames for the dashboard + PURE re-solve helpers.

``build_frames(cfg, demo_dates=None)`` writes ``artifacts/frames.pkl`` =
    dict[(date, shift_id, p)] -> {
        "risk":        {corridor_id: lambda_upper},
        "placement":   {corridor_id: units},
        "coverage_pct": float,
        "exp_resp_min": float,
        "by_corridor": {corridor_id: {...sim detail...}},
        "diversions":  {...diversions.json...},
        "briefing":    {"orders":[...], "summary_text": str, "grounded": bool},
    }

EVERYTHING is pre-computed so the UI only swaps a data pointer on slider move
(no recompute -> no pydeck flicker).

The interactive what-ifs (#units change, close-a-corridor, inject-planned-event)
are factored into PURE FUNCTIONS here so they can be unit-tested headlessly; the
dashboard just calls them. They re-solve with ``src.optimize.solve_mexclp`` (fast
at 21 nodes) and re-score with ``src.simulate.expected_response``.
"""
from __future__ import annotations

import json
import pickle

import os
import sys

import numpy as np
import pandas as pd

# --- path bootstrap: ml/ on path for `import src.*`, project root for `import app.*` ---
_APP = os.path.dirname(os.path.abspath(__file__))   # .../app
_PROJ = os.path.dirname(_APP)                         # .../Round_2
_ML = os.path.join(_PROJ, "ml")
for _p in (_ML, _PROJ):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from src.config import PATHS, Cfg, SHIFT_LABELS
from src import travel_time as TT
from src import optimize as OPT
from src import simulate as SIM
from src import briefing as BRIEF


# ---------------------------------------------------------------------------
# Shared context loader (artifacts -> the few objects every helper needs)
# ---------------------------------------------------------------------------

def load_context(cfg: Cfg | None = None) -> dict:
    """Load corridors, forecast, tt, coverage, q, vuln, diversions, names ONCE.

    Returns a plain dict the dashboard caches with @st.cache_data and every pure
    helper accepts, so nothing re-reads artifacts on each interaction.
    """
    cfg = cfg or Cfg()
    corridors = TT.load_corridors()
    n = len(corridors)
    forecast = pd.read_parquet(PATHS["forecast"])

    try:
        tt = np.load(PATHS["tt_matrix"])
        if tt.shape != (n, n):
            raise ValueError("tt shape mismatch")
    except Exception:  # noqa: BLE001 - rebuild from corridors if missing/stale
        tt = TT.get_tt_matrix(corridors, backend="haversine",
                              speed_kmph=cfg.speed_kmph, cache=False)

    cov = TT.coverage_matrix(tt, cfg.tau_min)

    # representative busy fraction q (from staffing if present, else default)
    q = 0.2
    try:
        staffing = pd.read_parquet(PATHS["staffing"])
        q = OPT.system_busy_fraction(staffing)
    except Exception:  # noqa: BLE001
        pass

    vuln = OPT.derive_vuln(forecast, cfg)

    try:
        with open(PATHS["diversions"], encoding="utf-8") as fh:
            diversions = json.load(fh)
    except Exception:  # noqa: BLE001
        diversions = {}

    try:
        with open(PATHS["allocation_summary"], encoding="utf-8") as fh:
            summary = json.load(fh)
    except Exception:  # noqa: BLE001
        summary = {}

    names = {int(r.corridor_id): r.name for r in corridors.itertuples()}

    return {
        "cfg": cfg,
        "corridors": corridors,
        "n": n,
        "forecast": forecast,
        "tt": tt,
        "coverage": cov,
        "q": float(q),
        "vuln": list(vuln),
        "diversions": diversions,
        "summary": summary,
        "names": names,
        "tau_min": float(cfg.tau_min),
    }


# ---------------------------------------------------------------------------
# Demand extraction
# ---------------------------------------------------------------------------

def demand_vector(forecast: pd.DataFrame, date, shift_id: int, n: int,
                  col: str = "lambda_upper") -> np.ndarray:
    """Per-corridor demand vector (length n) for one (date, shift), 0-filled."""
    sub = forecast[(forecast["date"] == date) & (forecast["shift_id"] == int(shift_id))]
    vec = np.zeros(n, dtype=float)
    for r in sub.itertuples():
        cid = int(r.corridor_id)
        if 0 <= cid < n:
            vec[cid] = float(getattr(r, col))
    return vec


# ---------------------------------------------------------------------------
# PURE re-solve helpers (UNIT-TESTABLE; the dashboard only calls these)
# ---------------------------------------------------------------------------

def solve_placement(demand, ctx: dict, p: int, tau_min: float | None = None) -> dict:
    """Re-solve MEXCLP + score with the analytical sim for a given demand & p.

    Returns dict: placement{cid:units}, coverage_pct, exp_resp_min, gini, by_corridor,
    status, p, q. Pure: depends only on inputs + ctx (no global state, no I/O).
    """
    cfg = ctx["cfg"]
    tau = float(tau_min if tau_min is not None else ctx["tau_min"])
    tt = ctx["tt"]
    q = ctx["q"]
    cov = TT.coverage_matrix(tt, tau)  # recompute in case tau changed

    sol = OPT.solve_mexclp(demand, cov, int(p), q, vuln_idx=ctx["vuln"])
    sim = SIM.expected_response(demand, sol["placement"], tt, q, tau)
    sol["coverage_pct"] = sim["coverage_pct"]
    sol["exp_resp_min"] = sim["exp_resp_min"]
    sol["by_corridor"] = sim["by_corridor"]
    return sol


def baseline_no_action(demand, ctx: dict, p: int, tau_min: float | None = None) -> dict:
    """No-pre-positioning baseline (uniform spread) scored on the same demand."""
    tau = float(tau_min if tau_min is not None else ctx["tau_min"])
    plc = SIM.uniform_placement(ctx["n"], int(p))
    sim = SIM.expected_response(demand, plc, ctx["tt"], ctx["q"], tau)
    return {"placement": plc, "coverage_pct": sim["coverage_pct"],
            "exp_resp_min": sim["exp_resp_min"], "by_corridor": sim["by_corridor"]}


def inject_planned_event(demand, ctx: dict, corridor_id: int, p: int,
                         spike_to: float | None = None,
                         tau_min: float | None = None) -> dict:
    """Spike one corridor's demand to max (rally/concert/VIP) and RE-SOLVE.

    Proves Theme-2 'Planned + Unplanned': a planned event injects demand at
    ``corridor_id`` -> MEXCLP reallocates a DEDICATED on-site unit there + shifts
    the rest. A planned mega-event needs on-scene staging, not merely a neighbour
    within tau, so we make the injected corridor self-coverable only (its spiked
    demand is captured only by staging ON it) -> the solver must place a unit
    there. Returns the new solution plus ``injected_demand`` and the corridor's
    ``diversion``/barricade plan (if any).
    """
    cfg = ctx["cfg"]
    tau = float(tau_min if tau_min is not None else ctx["tau_min"])
    tt = ctx["tt"]
    q = ctx["q"]
    d = np.asarray(demand, dtype=float).copy()
    cid = int(corridor_id)
    if spike_to is None:
        # spike to a level that dominates: max observed upper + headroom
        spike_to = float(max(d.max(), 1.0) * 2.0 + 5.0)
    if 0 <= cid < d.shape[0]:
        d[cid] = max(d[cid], float(spike_to))

    cov = TT.coverage_matrix(tt, tau)
    if 0 <= cid < ctx["n"]:
        cov[cid, :] = 0          # planned event -> on-site staging only
        cov[cid, cid] = 1
    sol = OPT.solve_mexclp(d, cov, int(p), q, vuln_idx=ctx["vuln"])
    sim = SIM.expected_response(d, sol["placement"], tt, q, tau)
    sol["coverage_pct"] = sim["coverage_pct"]
    sol["exp_resp_min"] = sim["exp_resp_min"]
    sol["by_corridor"] = sim["by_corridor"]
    sol["injected_demand"] = d.tolist()
    sol["injected_corridor"] = cid
    sol["spike_to"] = float(spike_to)
    sol["diversion"] = (ctx.get("diversions") or {}).get(str(cid))
    return sol


def close_corridor(demand, ctx: dict, corridor_id: int, p: int,
                   tau_min: float | None = None) -> dict:
    """What-if: close a corridor -> it can't host/route a unit; return detour + KPIs.

    Re-solves with the closed corridor removed from candidate sites AND from
    coverage (no unit may be staged there, nor counted as covering others through
    it). Returns the new solution + the diversion (detour) for the closed corridor.
    """
    cfg = ctx["cfg"]
    tau = float(tau_min if tau_min is not None else ctx["tau_min"])
    tt = np.array(ctx["tt"], dtype=float).copy()
    cid = int(corridor_id)
    n = ctx["n"]

    # remove the closed corridor as a viable staging/coverage hub:
    # make travel TO/FROM it effectively infinite so it is never chosen and never
    # covers neighbours, but keep its own demand so we see the unmet impact.
    big = float(tt.max() * 10.0 + 1e3)
    if 0 <= cid < n:
        tt[cid, :] = big
        tt[:, cid] = big
        tt[cid, cid] = 0.0  # still its own location for response accounting

    cov = TT.coverage_matrix(tt, tau)
    # forbid staging on the closed corridor: zero its candidate column in coverage
    if 0 <= cid < n:
        cov[:, cid] = 0

    sol = OPT.solve_mexclp(demand, cov, int(p), ctx["q"], vuln_idx=ctx["vuln"])
    sim = SIM.expected_response(demand, sol["placement"], tt, ctx["q"], tau)
    sol["coverage_pct"] = sim["coverage_pct"]
    sol["exp_resp_min"] = sim["exp_resp_min"]
    sol["by_corridor"] = sim["by_corridor"]
    sol["closed_corridor"] = cid
    sol["diversion"] = (ctx.get("diversions") or {}).get(str(cid))
    return sol


# ---------------------------------------------------------------------------
# Briefing context assembly (turn a solution into briefing-ready JSON)
# ---------------------------------------------------------------------------

def briefing_payload(demand, sol: dict, ctx: dict, date, shift_id: int,
                     baseline: dict | None = None) -> dict:
    """Assemble the JSON ``make_briefing`` consumes from a solved frame."""
    d = np.asarray(demand, dtype=float)
    n = ctx["n"]
    risk = {int(i): float(d[i]) for i in range(n)}
    placement = {int(k): int(v) for k, v in sol.get("placement", {}).items()}
    by = sol.get("by_corridor", {})
    exp_resp = {int(i): (by[i]["exp_resp"] if i in by and by[i]["exp_resp"] is not None
                         else None) for i in range(n)}
    covered = {int(i): bool(by[i]["covered"]) for i in by} if by else {}
    payload = {
        "risk": risk,
        "placement": placement,
        "exp_resp": exp_resp,
        "covered": covered,
        "names": ctx["names"],
        "coverage_pct": sol.get("coverage_pct"),
        "exp_resp_min": sol.get("exp_resp_min"),
        "diversions": ctx.get("diversions") or {},
        "date": str(date),
        "shift_label": SHIFT_LABELS.get(int(shift_id), f"shift {shift_id}"),
    }
    if baseline is not None:
        payload["baseline_exp_resp_min"] = baseline.get("exp_resp_min")
        payload["baseline_coverage_pct"] = baseline.get("coverage_pct")
    return payload


# ---------------------------------------------------------------------------
# Demo-date selection + frame builder
# ---------------------------------------------------------------------------

def pick_demo_dates(forecast: pd.DataFrame, window: int = 6) -> list:
    """Pick a small busy contiguous window of dates to keep replay smooth.

    Strategy: rank dates by total predicted intensity, take the busiest date, then
    grow a contiguous ``window``-day block around it from the sorted date list.
    """
    dates = sorted(forecast["date"].unique())
    if len(dates) <= window:
        return list(dates)
    busy = (forecast.groupby("date")["lambda_point"].sum()
            .sort_values(ascending=False))
    peak = busy.index[0]
    idx = dates.index(peak)
    half = window // 2
    start = max(0, min(idx - half, len(dates) - window))
    return list(dates[start:start + window])


def build_frames(cfg: Cfg | None = None, demo_dates=None,
                 p_values=None) -> dict:
    """Pre-compute every replay frame and write ``artifacts/frames.pkl``.

    For each (date, shift_id, p): risk vector, MEXCLP placement, coverage / expected
    response (Larson sim), diversions, and a grounded briefing. Returns the dict.
    """
    cfg = cfg or Cfg()
    ctx = load_context(cfg)
    forecast = ctx["forecast"]
    n = ctx["n"]

    if demo_dates is None:
        demo_dates = pick_demo_dates(forecast, window=6)
    demo_dates = [d for d in demo_dates if d in set(forecast["date"].unique())]
    if not demo_dates:  # safety: fall back to first available date
        demo_dates = [sorted(forecast["date"].unique())[0]]

    if p_values is None:
        # baseline budget + a couple of neighbours so the #units slider has cache
        base = int(cfg.p_units)
        p_values = sorted({max(2, base - 4), max(2, base - 2), base,
                           base + 2, base + 4})

    shifts = sorted(int(s) for s in forecast["shift_id"].unique())

    frames: dict = {}
    for date in demo_dates:
        for sid in shifts:
            demand = demand_vector(forecast, date, sid, n)
            base_na = baseline_no_action(demand, ctx, int(cfg.p_units))
            for p in p_values:
                sol = solve_placement(demand, ctx, int(p))
                payload = briefing_payload(demand, sol, ctx, date, sid,
                                           baseline=base_na)
                brief = BRIEF.make_briefing(payload, use_llm=False)
                frames[(str(date), int(sid), int(p))] = {
                    "risk": payload["risk"],
                    "placement": payload["placement"],
                    "coverage_pct": sol["coverage_pct"],
                    "exp_resp_min": sol["exp_resp_min"],
                    "by_corridor": sol.get("by_corridor", {}),
                    "baseline_exp_resp_min": base_na["exp_resp_min"],
                    "baseline_coverage_pct": base_na["coverage_pct"],
                    "gini": sol.get("gini"),
                    "diversions": ctx["diversions"],
                    "briefing": brief,
                }

    meta = {
        "demo_dates": [str(d) for d in demo_dates],
        "shifts": shifts,
        "p_values": [int(p) for p in p_values],
        "default_p": int(cfg.p_units),
        "tau_min": float(cfg.tau_min),
        "q": ctx["q"],
        "vuln": ctx["vuln"],
        "summary": ctx["summary"],
    }
    out = {"frames": frames, "meta": meta}

    with open(PATHS["frames"], "wb") as fh:
        pickle.dump(out, fh, protocol=pickle.HIGHEST_PROTOCOL)
    return out


if __name__ == "__main__":
    res = build_frames(Cfg())
    fr = res["frames"]
    print(f"wrote {PATHS['frames']} : {len(fr)} frames")
    k = next(iter(fr))
    print("sample key:", k)
    print("sample coverage_pct:", round(fr[k]["coverage_pct"], 1),
          "exp_resp_min:", round(fr[k]["exp_resp_min"], 2))
    print("meta:", {x: res["meta"][x] for x in ("demo_dates", "shifts", "p_values")})
