"""Optimization layer — STAFFING (queueing) + PLACEMENT (MEXCLP, robust + fair).

LEARNED forecast (lambda) -> PRESCRIBED how-many (Erlang-C) + where (MEXCLP).

STAFFING (how many, per corridor x shift):
  mu     = 1 / mean clearance hours, from lifelines WeibullAFTFitter on the raw
           event log (right-censored: event=1 iff an end timestamp exists). MEAN
           (not median); fallback mean 0.75h + sensitivity note if <50 observed.
  lambda = PEAK-HOUR rate within the shift (Erlang-C needs a stationary rate; an
           8h average understaffs the rush). We scale the forecast shift-count by
           the historical peak-hour fraction within that shift.
  a = lambda / mu (offered load) -> erlang_c -> servers_for_target -> c, q=a/c.

PLACEMENT (where, per date x shift, p units):
  MEXCLP, demand = lambda_upper (robust). Objective PRE-LINEARIZED:
  W_k = (1-q) q^(k-1) static numpy array (CBC is MILP-only; never q**(k-1) in PuLP).
  SOFT fairness floor: slack S_i>=0, z_i + S_i >= 1 for vulnerable corridors,
  objective -= M * sum S_i -> always solvable, never INFEASIBLE.

Baselines (for the deck): MCLP (q->0 via spopt), p-median (spopt), random,
volume-greedy.
"""
from __future__ import annotations

import json
import math
import warnings
from math import lgamma

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg, N_SHIFTS, SHIFT_STARTS
from src import contracts as C
from src import travel_time as TT
from src import simulate as SIM

_cfg = Cfg()

# ----------------------------------------------------------------------------
# STAFFING — queueing (Erlang-C, peak-hour SIPP, AFT service time)
# ----------------------------------------------------------------------------

_DEFAULT_MEAN_SERVICE_HR = 0.75  # fallback if too few observed clearances
_MIN_OBSERVED = 50
_CLEARANCE_HORIZON_HR = 3.0      # on-scene clearance horizon (median observed ~1h;
                                 # records beyond this are admin-stale closures)


def offered_load(lmbda_per_hr: float, mean_service_hr: float) -> float:
    """Offered load a = lambda / mu = lambda_per_hr * mean_service_hr (Erlangs)."""
    return float(lmbda_per_hr) * float(mean_service_hr)


def _log_factorial(k: int) -> float:
    return lgamma(k + 1)


def erlang_c(c: int, a: float) -> float:
    """P(wait > 0) in an M/M/c queue. Factorial-safe (log-space) numpy impl.

    c = servers (int), a = offered load (Erlangs). Returns 1.0 if a >= c (unstable).
    """
    c = int(c)
    a = float(a)
    if c <= 0:
        return 1.0
    if a >= c:
        return 1.0
    if a <= 0:
        return 0.0
    # log-space terms a^k / k!  for k = 0..c  (avoid overflow on large a/c)
    ks = np.arange(0, c + 1)
    log_terms = ks * math.log(a) - np.array([_log_factorial(int(k)) for k in ks])
    terms = np.exp(log_terms)
    s = terms[:c].sum()                 # sum_{k=0}^{c-1} a^k/k!
    top = terms[c] / (1.0 - a / c)       # a^c / (c! (1 - a/c))
    return float(top / (s + top))


def servers_for_target(a: float, mu: float, tau_hr: float, p_target: float = _cfg.p_target) -> int:
    """Smallest c s.t. P(wait>tau) = erlang_c(c,a)*exp(-(c-a)*mu*tau) <= p_target."""
    a = float(a)
    c = max(1, int(np.ceil(a)) + 1)
    # hard cap to stay finite if p_target is unreachable
    cap = max(c + 50, int(np.ceil(a)) + 50)
    while c < cap:
        pw = erlang_c(c, a) * math.exp(-(c - a) * mu * tau_hr)
        if pw <= p_target:
            return c
        c += 1
    return cap


def _parse_dt(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, format="mixed", utc=True, errors="coerce")


def fit_service_time(raw: pd.DataFrame) -> dict:
    """WeibullAFTFitter on clearance durations -> mean service hours + diagnostics.

    Duration = end - start, where end = first available of closed/resolved/end
    datetime. event_observed = 1 if any end present (else right-censored at a large
    horizon). Uses the fitted-distribution MEAN. Falls back to 0.75h if <50 observed.
    """
    start = _parse_dt(raw["start_datetime"])
    ends = []
    for col in ("closed_datetime", "resolved_datetime", "end_datetime"):
        if col in raw.columns:
            ends.append(_parse_dt(raw[col]))
    if not ends:
        warnings.warn("[staffing] no end columns; using default service time")
        return {"mean_service_hr": _DEFAULT_MEAN_SERVICE_HR, "n_observed": 0,
                "method": "default", "note": "no end columns in raw"}

    end = ends[0]
    for e in ends[1:]:
        end = end.fillna(e)

    observed = end.notna() & start.notna()
    dur_hr = (end - start).dt.total_seconds() / 3600.0
    # clean: positive, finite, reasonable cap (drop clock-skew negatives / absurd)
    valid_obs = observed & (dur_hr > 0) & np.isfinite(dur_hr) & (dur_hr < 24 * 7)
    n_observed = int(valid_obs.sum())

    if n_observed < _MIN_OBSERVED:
        return {
            "mean_service_hr": _DEFAULT_MEAN_SERVICE_HR,
            "n_observed": n_observed,
            "method": "default_low_n",
            "note": f"<{_MIN_OBSERVED} observed clearances; assumed mean "
                    f"{_DEFAULT_MEAN_SERVICE_HR}h (sensitivity-sweep recommended)",
        }

    # Administrative-closure guard: many "end" timestamps are batch CLOSED/RESOLVED
    # records stamped long after the incident actually cleared (median observed ~1h
    # but a long admin tail to 100+h). Beyond a clearance horizon we right-censor
    # so the fit reflects on-scene clearance, not paperwork. Right-censor unobserved
    # too. NOTE: with heavy censoring + decreasing Weibull hazard (rho<1) the
    # UNBOUNDED AFT mean is ill-defined (extrapolates to 100+h) -> we use the AFT
    # RESTRICTED mean (RMST) up to the horizon: bounded, method-grounded, and
    # conservative (errs toward over-staffing, as Green-Kolesar-Whitt advises).
    horizon = _CLEARANCE_HORIZON_HR
    admin_tail = valid_obs & (dur_hr > horizon)

    T = dur_hr.copy()
    T[~valid_obs] = horizon                        # never observed -> censored now
    T[admin_tail] = horizon                        # admin outliers -> censored
    T = T.clip(lower=1.0 / 60.0, upper=horizon)    # >=1 min for AFT, <=horizon
    E = (valid_obs & ~admin_tail).astype(int)      # event only if a real clearance

    df = pd.DataFrame({"T": T.to_numpy(), "E": E.to_numpy()})
    df = df[np.isfinite(df["T"].to_numpy())]
    n_event = int(df["E"].sum())
    empirical_onscene = float(T[E.astype(bool)].mean())
    try:
        from lifelines import WeibullAFTFitter
        from scipy.special import gamma as _gamma_fn, gammainc as _gammainc

        aft = WeibullAFTFitter()
        aft.fit(df, duration_col="T", event_col="E")
        lam = float(np.exp(aft.params_.loc[("lambda_", "Intercept")]))
        rho = float(np.exp(aft.params_.loc[("rho_", "Intercept")]))
        # RMST of Weibull(lam, rho) up to tau=horizon:
        #   E[min(T,tau)] = lam*Gamma(1+1/rho)*P(1+1/rho, (tau/lam)^rho) + tau*S(tau)
        # gammainc is the regularized lower-incomplete gamma (== CDF factor P).
        x = (horizon / lam) ** rho
        s_tau = math.exp(-x)
        mean_hr = lam * _gamma_fn(1.0 + 1.0 / rho) * _gammainc(1.0 + 1.0 / rho, x) + horizon * s_tau
        if not np.isfinite(mean_hr) or mean_hr <= 0:
            raise ValueError("non-finite AFT RMST")
        method = "weibull_aft_rmst"
        note = (f"WeibullAFTFitter restricted mean (RMST<={horizon:.1f}h) over "
                f"{n_event} on-scene clearances; rho={rho:.2f}; "
                f"empirical on-scene mean={empirical_onscene:.2f}h; "
                f"{(1 - valid_obs.mean()) * 100:.0f}% never-closed -> SENSITIVITY: "
                f"unbounded AFT mean ill-defined under censoring, RMST used.")
    except Exception as exc:  # noqa: BLE001 - fallback to empirical on-scene mean
        mean_hr = empirical_onscene
        method = "empirical_mean"
        note = f"AFT failed ({exc}); empirical mean of on-scene clearances"

    mean_hr = float(np.clip(mean_hr, 0.1, horizon))  # bounded by clearance horizon
    return {"mean_service_hr": mean_hr, "n_observed": n_observed,
            "n_event": n_event, "horizon_hr": horizon,
            "empirical_onscene_hr": empirical_onscene,
            "method": method, "note": note}


def peak_hour_fractions(raw: pd.DataFrame) -> dict:
    """Per shift_id: fraction of the shift's incidents falling in its busiest hour.

    Erlang-C wants the peak-hour rate, not the 8h average. We compute the historical
    hour-of-day incident profile, bin hours into shifts, and take
    max_hour_count / shift_count for each shift. Returns {shift_id: fraction in
    [1/8, 1]} (>= uniform 1/8).
    """
    start = _parse_dt(raw["start_datetime"]).dropna()
    ist = start.dt.tz_convert("Asia/Kolkata")
    hours = ist.dt.hour.to_numpy()
    by_hour = np.bincount(hours, minlength=24).astype(float)

    starts = list(SHIFT_STARTS)
    fracs = {}
    for sid in range(N_SHIFTS):
        h0 = starts[sid]
        shift_hours = [(h0 + d) % 24 for d in range(24 // N_SHIFTS)]
        counts = by_hour[shift_hours]
        total = counts.sum()
        if total <= 0:
            fracs[sid] = 1.0 / len(shift_hours)
        else:
            fracs[sid] = float(counts.max() / total)
    return fracs


def build_staffing(forecast: pd.DataFrame, raw: pd.DataFrame, cfg: Cfg = _cfg) -> pd.DataFrame:
    """Per corridor x shift staffing via Erlang-C on peak-hour load. Writes parquet.

    Aggregates the forecast over dates -> mean shift count per corridor x shift,
    scales to the peak hour, computes a = lambda_peak * mean_service_hr, then the
    smallest c meeting the P(wait>tau) target. q = a / c (self-consistent busy
    fraction). Columns = contracts.STAFFING_COLS.
    """
    svc = fit_service_time(raw)
    mu = 1.0 / svc["mean_service_hr"]
    fracs = peak_hour_fractions(raw)
    hours_per_shift = 24 // N_SHIFTS

    # mean forecast count per corridor x shift (across all dates)
    agg = (
        forecast.groupby(["corridor_id", "shift_id"])["lambda_point"]
        .mean()
        .reset_index(name="lambda_shift")
    )

    rows = []
    for _, r in agg.iterrows():
        sid = int(r["shift_id"])
        cid = int(r["corridor_id"])
        # shift count -> per-hour average -> scale to peak hour
        lam_hr_avg = float(r["lambda_shift"]) / hours_per_shift
        lam_peak_hr = lam_hr_avg * (fracs[sid] * hours_per_shift)
        a = offered_load(lam_peak_hr, svc["mean_service_hr"])
        c = servers_for_target(a, mu, cfg.resp_tau_hr, cfg.p_target)
        c = max(1, int(c))
        q = float(min(a / c, 0.999)) if c > 0 else 0.0
        rows.append({
            "corridor_id": cid,
            "shift_id": sid,
            "a_offered": float(a),
            "c_required": int(c),
            "q": q,
        })

    df = pd.DataFrame(rows, columns=C.STAFFING_COLS)
    df = df.sort_values(["corridor_id", "shift_id"]).reset_index(drop=True)
    C.check_cols(df, C.STAFFING_COLS, "staffing")
    df.to_parquet(PATHS["staffing"], index=False)
    df.attrs["service"] = svc
    return df


def system_busy_fraction(staffing: pd.DataFrame) -> float:
    """A single representative q for MEXCLP / simulation = total a / total c."""
    tot_a = float(staffing["a_offered"].sum())
    tot_c = float(staffing["c_required"].sum())
    if tot_c <= 0:
        return 0.3
    return float(np.clip(tot_a / tot_c, 0.01, 0.95))


# ----------------------------------------------------------------------------
# PLACEMENT — MEXCLP (PuLP), pre-linearized + soft fairness
# ----------------------------------------------------------------------------

def _gini(values: np.ndarray) -> float:
    """Gini coefficient of a non-negative vector (0 = equal). Used on coverage."""
    v = np.asarray(values, dtype=float).reshape(-1)
    if v.size == 0:
        return 0.0
    v = np.sort(np.clip(v, 0, None))
    if v.sum() == 0:
        return 0.0
    n = v.size
    idx = np.arange(1, n + 1)
    return float((2.0 * (idx * v).sum()) / (n * v.sum()) - (n + 1.0) / n)


def solve_mexclp(demand, coverage: np.ndarray, p: int, q: float, vuln_idx=None) -> dict:
    """MEXCLP placement of p units (PuLP+CBC). Robust demand + SOFT fairness.

    Parameters
    ----------
    demand    : per-corridor demand (lambda_upper recommended).
    coverage  : 0/1 matrix [i, j] = 1 if a unit at j covers corridor i.
    p         : number of units to place.
    q         : busy fraction (static; weights W_k = (1-q) q^(k-1) pre-linearized).
    vuln_idx  : iterable of corridor indices to softly guarantee >=1 coverage.

    Returns dict: placement{cid:units}, coverage_pct, exp_resp_min, gini, slack,
    plus expected_coverage (busy-adjusted objective value).
    """
    import pulp

    d = np.asarray(demand, dtype=float).reshape(-1)
    cov = np.asarray(coverage)
    n = d.shape[0]
    p = int(p)
    q = float(np.clip(q, 0.0, 0.999))
    vuln_idx = list(vuln_idx) if vuln_idx is not None else []

    # PRE-LINEARIZE the busy-fraction weights (constants, NOT decision vars)
    W = np.array([(1.0 - q) * (q ** (k - 1)) for k in range(1, p + 1)], dtype=float)

    cover_sets = {i: np.nonzero(cov[i] > 0)[0].tolist() for i in range(n)}

    prob = pulp.LpProblem("MEXCLP", pulp.LpMaximize)
    x = {j: pulp.LpVariable(f"x_{j}", lowBound=0, upBound=p, cat="Integer") for j in range(n)}
    y = {(i, k): pulp.LpVariable(f"y_{i}_{k}", cat="Binary")
         for i in range(n) for k in range(1, p + 1)}

    # soft-fairness slack (only for vulnerable corridors)
    S = {i: pulp.LpVariable(f"S_{i}", lowBound=0, upBound=1, cat="Continuous")
         for i in vuln_idx}
    big_m = float(d.sum() + 1.0) * 10.0  # dwarfs any coverage gain -> floor honored if feasible

    # OBJECTIVE: max sum_i d_i sum_k W_k y_{i,k}  -  M sum_{vuln} S_i
    prob += (
        pulp.lpSum(d[i] * W[k - 1] * y[(i, k)] for i in range(n) for k in range(1, p + 1))
        - big_m * pulp.lpSum(S[i] for i in vuln_idx)
    )

    # C1: coverage count bounded by units within reach
    for i in range(n):
        prob += pulp.lpSum(y[(i, k)] for k in range(1, p + 1)) <= pulp.lpSum(x[j] for j in cover_sets[i])
    # C2: budget
    prob += pulp.lpSum(x[j] for j in range(n)) == p
    # C3: order y_{i,k} <= y_{i,k-1}
    for i in range(n):
        for k in range(2, p + 1):
            prob += y[(i, k)] <= y[(i, k - 1)]
    # SOFT fairness: y_{i,1} + S_i >= 1  (z_i == y_{i,1})
    for i in vuln_idx:
        prob += y[(i, 1)] + S[i] >= 1

    prob.solve(pulp.PULP_CBC_CMD(msg=0))

    placement = {int(j): int(round(x[j].value() or 0)) for j in range(n)
                 if (x[j].value() or 0) > 0.5}
    slack = {int(i): float(S[i].value() or 0.0) for i in vuln_idx}

    # coverage / expected-coverage from the solution
    units = np.zeros(n)
    for j, u in placement.items():
        units[j] = u
    units_in_reach = cov @ units  # per corridor i: total units within tau
    covered = (units_in_reach >= 1).astype(float)
    dsum = d.sum() if d.sum() > 0 else float(n)
    coverage_pct = float((d * covered).sum() / dsum * 100.0)

    # busy-adjusted expected coverage (the MEXCLP objective, normalized to %)
    kcov = np.minimum(units_in_reach.astype(int), p)
    exp_cov_frac = np.zeros(n)
    for i in range(n):
        if kcov[i] > 0:
            exp_cov_frac[i] = W[:kcov[i]].sum()
    expected_coverage = float((d * exp_cov_frac).sum() / dsum * 100.0)

    gini = _gini((d * covered))

    return {
        "placement": placement,
        "coverage_pct": coverage_pct,
        "expected_coverage": expected_coverage,
        "exp_resp_min": None,        # filled by caller via simulate (needs tt)
        "gini": gini,
        "slack": slack,
        "status": pulp.LpStatus[prob.status],
        "q": q,
        "p": p,
    }


# ----------------------------------------------------------------------------
# BASELINES (for the deck) — MCLP / p-median (spopt) + random + volume-greedy
# ----------------------------------------------------------------------------

def baseline_random(n: int, p: int, seed: int = _cfg.seed) -> dict:
    return SIM.random_placement(n, p, seed)


def baseline_volume(demand, p: int) -> dict:
    return SIM.volume_placement(demand, p)


def baseline_mclp(demand, tt: np.ndarray, p: int, tau_min: float = _cfg.tau_min) -> dict:
    """MCLP (q->0) via spopt -> placement dict. Falls back to a greedy MCLP."""
    d = np.asarray(demand, dtype=float).reshape(-1)
    n = d.shape[0]
    try:
        from spopt.locate import MCLP
        import pulp

        # spopt MCLP: cost matrix [demand, facility]; coverage via service_radius.
        mclp = MCLP.from_cost_matrix(
            np.asarray(tt, dtype=float), d, service_radius=float(tau_min), p_facilities=int(p)
        )
        mclp = mclp.solve(pulp.PULP_CBC_CMD(msg=0))
        # selected facilities
        sel = []
        for j in range(n):
            var = mclp.fac_vars[j]
            if (var.value() or 0) > 0.5:
                sel.append(j)
        return {int(j): 1 for j in sel} if sel else _greedy_mclp(d, tt, p, tau_min)
    except Exception as exc:  # noqa: BLE001
        warnings.warn(f"[baseline_mclp] spopt failed ({exc}); greedy fallback")
        return _greedy_mclp(d, tt, p, tau_min)


def _greedy_mclp(demand, tt: np.ndarray, p: int, tau_min: float) -> dict:
    """Greedy max-coverage: repeatedly add the facility covering most uncovered demand."""
    d = np.asarray(demand, dtype=float).reshape(-1)
    cov = (np.asarray(tt) <= tau_min)
    n = d.shape[0]
    chosen, covered = [], np.zeros(n, dtype=bool)
    for _ in range(min(p, n)):
        best_j, best_gain = None, -1.0
        for j in range(n):
            if j in chosen:
                continue
            newly = cov[:, j] & (~covered)
            gain = d[newly].sum()
            if gain > best_gain:
                best_gain, best_j = gain, j
        if best_j is None:
            break
        chosen.append(best_j)
        covered |= cov[:, best_j]
    return {int(j): 1 for j in chosen}


def baseline_pmedian(demand, tt: np.ndarray, p: int) -> dict:
    """p-median via spopt -> placement dict (min demand-weighted distance)."""
    d = np.asarray(demand, dtype=float).reshape(-1)
    n = d.shape[0]
    try:
        from spopt.locate import PMedian
        import pulp

        pm = PMedian.from_cost_matrix(np.asarray(tt, dtype=float), d, p_facilities=int(p))
        pm = pm.solve(pulp.PULP_CBC_CMD(msg=0))
        sel = [j for j in range(n) if (pm.fac_vars[j].value() or 0) > 0.5]
        return {int(j): 1 for j in sel} if sel else SIM.volume_placement(d, p)
    except Exception as exc:  # noqa: BLE001
        warnings.warn(f"[baseline_pmedian] spopt failed ({exc}); volume fallback")
        return SIM.volume_placement(d, p)


# ----------------------------------------------------------------------------
# VULN derivation + full allocation pipeline (writes artifacts)
# ----------------------------------------------------------------------------

def derive_vuln(forecast: pd.DataFrame, cfg: Cfg = _cfg, k: int = 3) -> list[int]:
    """Vulnerable corridors. Uses cfg.VULN if set, else the k lowest-total-incident
    corridors (demo proxy for under-served / low-volume corridors)."""
    if cfg.VULN:
        return list(cfg.VULN)
    totals = forecast.groupby("corridor_id")["lambda_point"].sum().sort_values()
    return [int(c) for c in totals.index[:k]]


def build_allocation(
    forecast: pd.DataFrame,
    corridors: pd.DataFrame,
    tt: np.ndarray,
    staffing: pd.DataFrame,
    cfg: Cfg = _cfg,
    time_budget_sec: float = 180.0,
) -> tuple[pd.DataFrame, dict]:
    """Solve MEXCLP per (date, shift) at p=cfg.p_units on lambda_upper; write parquet.

    If the full per-cell solve would exceed ``time_budget_sec``, fall back to one
    solve per shift_id on the MEAN lambda_upper and broadcast to all dates.
    Also writes allocation_summary.json with coverage/gini/exp_resp + baselines.
    """
    import time as _time

    cov = TT.coverage_matrix(tt, cfg.tau_min)
    n = len(corridors)
    p = int(cfg.p_units)
    q = system_busy_fraction(staffing)
    vuln = derive_vuln(forecast, cfg)

    cells = forecast[["date", "shift_id"]].drop_duplicates().sort_values(["date", "shift_id"])
    n_cells = len(cells)

    # estimate cost: time one solve, project
    pivot = forecast.pivot_table(index="corridor_id", columns=["date", "shift_id"],
                                 values="lambda_upper", fill_value=0.0).reindex(range(n), fill_value=0.0)

    t0 = _time.time()
    first_demand = pivot.iloc[:, 0].to_numpy()
    _ = solve_mexclp(first_demand, cov, p, q, vuln_idx=vuln)
    per_solve = max(_time.time() - t0, 1e-3)
    projected = per_solve * n_cells

    rows = []
    if projected <= time_budget_sec:
        mode = "per_cell"
        for (date, sid), _g in cells.set_index(["date", "shift_id"]).groupby(level=[0, 1]):
            demand = pivot[(date, sid)].to_numpy() if (date, sid) in pivot.columns else np.zeros(n)
            sol = solve_mexclp(demand, cov, p, q, vuln_idx=vuln)
            rows.extend(_alloc_rows(date, sid, p, sol, cov, demand, tt, q, cfg))
    else:
        mode = "per_shift_broadcast"
        warnings.warn(f"[allocation] projected {projected:.1f}s > budget; per-shift broadcast")
        shift_demand = (forecast.groupby(["corridor_id", "shift_id"])["lambda_upper"]
                        .mean().reset_index())
        shift_sol = {}
        for sid in range(N_SHIFTS):
            dser = shift_demand[shift_demand.shift_id == sid].set_index("corridor_id")["lambda_upper"]
            demand = dser.reindex(range(n), fill_value=0.0).to_numpy()
            shift_sol[sid] = (solve_mexclp(demand, cov, p, q, vuln_idx=vuln), demand)
        for _, cell in cells.iterrows():
            date, sid = cell["date"], int(cell["shift_id"])
            sol, demand = shift_sol[sid]
            # use this cell's actual demand for the reported KPIs
            cell_demand = pivot[(date, sid)].to_numpy() if (date, sid) in pivot.columns else demand
            rows.extend(_alloc_rows(date, sid, p, sol, cov, cell_demand, tt, q, cfg))

    alloc = pd.DataFrame(rows, columns=C.ALLOCATION_COLS)
    C.check_cols(alloc, C.ALLOCATION_COLS, "allocation")
    alloc.to_parquet(PATHS["allocation"], index=False)

    summary = _allocation_summary(forecast, cov, tt, p, q, vuln, n, cfg)
    summary["mode"] = mode
    summary["service_note"] = staffing.attrs.get("service", {})
    with open(PATHS["allocation_summary"], "w", encoding="utf-8") as fh:
        json.dump(summary, fh, indent=2, default=float)
    return alloc, summary


def _alloc_rows(date, sid, p, sol, cov, demand, tt, q, cfg) -> list[dict]:
    """Expand a single MEXCLP solution into per-corridor allocation rows."""
    placement = sol["placement"]
    units = np.zeros(len(demand))
    for j, u in placement.items():
        units[j] = u
    units_in_reach = cov @ units
    covered = units_in_reach >= 1
    er = SIM.expected_response(demand, placement, tt, q, cfg.tau_min)["by_corridor"]
    rows = []
    for i in range(len(demand)):
        rows.append({
            "date": date,
            "shift_id": int(sid),
            "p": int(p),
            "corridor_id": int(i),
            "units": int(units[i]),
            "covered": bool(covered[i]),
            "exp_resp_min": (float(er[i]["exp_resp"]) if er[i]["exp_resp"] is not None else None),
        })
    return rows


def _allocation_summary(forecast, cov, tt, p, q, vuln, n, cfg) -> dict:
    """Headline KPIs on MEAN lambda_upper + baseline comparison (the deck numbers)."""
    mean_demand = (forecast.groupby("corridor_id")["lambda_upper"].mean()
                   .reindex(range(n), fill_value=0.0).to_numpy())

    opt = solve_mexclp(mean_demand, cov, p, q, vuln_idx=vuln)
    opt_sim = SIM.expected_response(mean_demand, opt["placement"], tt, q, cfg.tau_min)

    placements = {
        "optimized": opt["placement"],
        "random": baseline_random(n, p),
        "volume": baseline_volume(mean_demand, p),
        "mclp": baseline_mclp(mean_demand, tt, p, cfg.tau_min),
        "no_action": SIM.uniform_placement(n, p),
    }
    cmp = SIM.compare_placements(mean_demand, placements, tt, q, cfg.tau_min)

    def _cov(plc):
        units = np.zeros(n)
        for j, u in plc.items():
            units[j] = u
        covered = (cov @ units) >= 1
        dsum = mean_demand.sum() or float(n)
        return float((mean_demand * covered).sum() / dsum * 100.0)

    vs = {name: _cov(plc) for name, plc in placements.items() if name != "optimized"}

    return {
        "coverage_pct": opt["coverage_pct"],
        "expected_coverage_pct": opt["expected_coverage"],
        "gini": opt["gini"],
        "exp_resp_min": opt_sim["exp_resp_min"],
        "q": q,
        "p": p,
        "vuln": list(vuln),
        "slack_total": float(sum(opt["slack"].values())),
        "vs_baselines": {k: float(v) for k, v in vs.items()},
        "sim_table": cmp["table"],
    }


# ----------------------------------------------------------------------------
# One-shot driver (used by run_all / dashboard precompute)
# ----------------------------------------------------------------------------

def run(cfg: Cfg = _cfg) -> dict:
    """Full optimize pipeline: tt -> staffing -> allocation. Returns summary."""
    corridors = TT.load_corridors()
    forecast = pd.read_parquet(PATHS["forecast"])
    raw = pd.read_csv(PATHS["data_csv"], low_memory=False)

    tt = TT.get_tt_matrix(corridors, backend=("mappls" if cfg.USE_MAPPLS else "haversine"),
                          speed_kmph=cfg.speed_kmph, cache=True)
    staffing = build_staffing(forecast, raw, cfg)
    _, summary = build_allocation(forecast, corridors, tt, staffing, cfg)
    return summary


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=float))
