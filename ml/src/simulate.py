"""Analytical what-if (digital twin) — Larson 2-level expected response.

NOT a stateful discrete-event sim. We reuse the busy fraction ``q`` (a 2-level
approximation of Larson's hypercube queueing model):

    E[T_i] = (1 - q) * t_nearest(i) + q * t_second_nearest(i)

with prob (1-q) the nearest STAGED unit is free; with prob q it is busy -> fall
back to the 2nd-nearest staged unit. Fully vectorized over corridors -> instant,
no state bugs, academically grounded. Travel times are to nearest / 2nd-nearest
STAGED unit (a corridor with k>=1 units staged on it is its own nearest, t=0).

KPIs are demand-weighted:
    coverage_pct = sum_i d_i * 1[t_nearest_i <= tau] / sum_i d_i
    exp_resp_min = sum_i d_i * E[T_i] / sum_i d_i

Everything here is *modeled* (Larson 2-level approx), never *measured*.
"""
from __future__ import annotations

import numpy as np

from src.config import Cfg

_cfg = Cfg()


def _staged_columns(placement: dict, n: int) -> np.ndarray:
    """Indices of corridors that have >=1 unit staged on them."""
    staged = [j for j in range(n) if placement.get(j, 0) > 0]
    return np.asarray(staged, dtype=int)


def _nearest_two(tt: np.ndarray, staged_cols: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Per corridor i: travel time to nearest and 2nd-nearest staged unit (min).

    If no unit is staged -> inf for both. If only one staged corridor -> 2nd = 1st
    (best available; conservatively the same unit once free).
    """
    n = tt.shape[0]
    if staged_cols.size == 0:
        inf = np.full(n, np.inf)
        return inf, inf.copy()

    sub = tt[:, staged_cols]  # [n, n_staged] : time from each corridor to each staged unit
    if staged_cols.size == 1:
        t1 = sub[:, 0]
        return t1.copy(), t1.copy()

    # partial sort: two smallest per row
    part = np.partition(sub, 1, axis=1)
    t1 = part[:, 0]
    t2 = part[:, 1]
    return t1, t2


def expected_response(
    demand,
    placement: dict,
    tt: np.ndarray,
    q: float,
    tau: float = _cfg.tau_min,
) -> dict:
    """Larson 2-level expected response. Returns coverage_pct, exp_resp_min, by_corridor.

    Parameters
    ----------
    demand    : array-like of per-corridor demand weights (e.g. lambda_upper).
    placement : {corridor_id: units}.
    tt        : NxN travel-time matrix (minutes), corridors.csv order.
    q         : system busy fraction (from staffing / offered load).
    tau       : coverage radius (minutes).
    """
    tt = np.asarray(tt, dtype=float)
    n = tt.shape[0]
    d = np.asarray(demand, dtype=float).reshape(-1)
    if d.shape[0] != n:
        raise ValueError(f"demand length {d.shape[0]} != n_corridors {n}")

    q = float(np.clip(q, 0.0, 0.999))
    staged_cols = _staged_columns(placement, n)
    t1, t2 = _nearest_two(tt, staged_cols)

    et = (1.0 - q) * t1 + q * t2  # per-corridor expected response (min)

    covered = (t1 <= float(tau)).astype(float)
    dsum = d.sum()
    if dsum <= 0:
        dsum = float(n)
        d = np.ones(n)

    finite_et = np.where(np.isfinite(et), et, 0.0)
    finite_w = np.where(np.isfinite(et), d, 0.0)
    fw = finite_w.sum()
    exp_resp_min = float((finite_et * finite_w).sum() / fw) if fw > 0 else float("inf")
    coverage_pct = float((d * covered).sum() / dsum * 100.0)

    by_corridor = {
        int(i): {
            "t_nearest": float(t1[i]) if np.isfinite(t1[i]) else None,
            "t_second": float(t2[i]) if np.isfinite(t2[i]) else None,
            "exp_resp": float(et[i]) if np.isfinite(et[i]) else None,
            "covered": bool(covered[i]),
        }
        for i in range(n)
    }
    return {
        "coverage_pct": coverage_pct,
        "exp_resp_min": exp_resp_min,
        "by_corridor": by_corridor,
    }


def uniform_placement(n: int, p: int) -> dict:
    """No-action baseline: spread p units as evenly as possible over corridors."""
    base, extra = divmod(p, n)
    return {i: base + (1 if i < extra else 0) for i in range(n) if base + (1 if i < extra else 0) > 0}


def random_placement(n: int, p: int, seed: int = _cfg.seed) -> dict:
    """Random baseline: p units to p distinct corridors (or with repetition if p>n)."""
    rng = np.random.default_rng(seed)
    if p <= n:
        sites = rng.choice(n, size=p, replace=False)
    else:
        sites = rng.choice(n, size=p, replace=True)
    out: dict[int, int] = {}
    for j in sites:
        out[int(j)] = out.get(int(j), 0) + 1
    return out


def volume_placement(demand, p: int) -> dict:
    """Volume-greedy baseline: put all p units on the p highest-demand corridors."""
    d = np.asarray(demand, dtype=float).reshape(-1)
    top = np.argsort(-d)[:p]
    return {int(j): 1 for j in top}


def compare_placements(
    demand,
    placements: dict,
    tt: np.ndarray,
    q: float,
    tau: float = _cfg.tau_min,
) -> dict:
    """Run ``expected_response`` for several named placements -> KPI table + deltas.

    ``placements`` = {name: {corridor_id: units}}. Deltas are vs the 'no_action'
    entry if present, else vs the first key.
    """
    results = {
        name: expected_response(demand, plc, tt, q, tau)
        for name, plc in placements.items()
    }
    baseline_key = "no_action" if "no_action" in results else next(iter(results))
    base = results[baseline_key]
    table = {}
    for name, res in results.items():
        table[name] = {
            "coverage_pct": res["coverage_pct"],
            "exp_resp_min": res["exp_resp_min"],
            "d_coverage_pct_vs_base": res["coverage_pct"] - base["coverage_pct"],
            "d_exp_resp_min_vs_base": res["exp_resp_min"] - base["exp_resp_min"],
        }
    return {"baseline": baseline_key, "table": table, "full": results}
