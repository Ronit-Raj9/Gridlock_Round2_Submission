"""Credibility / validation pack -> outputs/ (figures PNG + tables CSV).

Every claim Praharī makes on a slide should have a figure here. This module
imports the SINGLE shared metric function (src.metrics.metric_fn) so there is
zero metric drift between training and evaluation.

Reports
-------
forecast_report()   model vs baselines (Poisson deviance + Precision@K) bar chart,
                    calibration plot (binned predicted vs observed rate), PICP.
face_validity()     top-K corridors by mean lambda_upper vs config.KNOWN_CHOKEPOINTS
                    (name-match hit table) + a risk-coloured scatter map; also the
                    no-label data-driven check (top-K predicted vs corridors that
                    actually saw the most incidents).
ablation_table()    drop each feature group (src.experiment.ablate) -> skill table
                    showing the groups are load-bearing.
allocation_report() GUARDED: Pareto coverage-vs-response + Gini, ONLY if
                    artifacts/allocation.parquet covers all 21 corridors; else a
                    "pending integration re-run" note is written and we continue.

All functions write to PATHS["outputs"] and return the path(s) they produced.
Run as a script to generate the whole pack.
"""
from __future__ import annotations

import json
import os
from dataclasses import replace

import matplotlib
matplotlib.use("Agg")  # headless: never needs a display
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from src.config import PATHS, KNOWN_CHOKEPOINTS, Cfg
from src.metrics import metric_fn

OUT = PATHS["outputs"]


# --------------------------------------------------------------------------- #
# Small IO helpers
# --------------------------------------------------------------------------- #
def _ensure_out() -> None:
    os.makedirs(OUT, exist_ok=True)


def _save_fig(fig, name: str) -> str:
    _ensure_out()
    path = os.path.join(OUT, name)
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)
    return path


def _save_csv(df: pd.DataFrame, name: str) -> str:
    _ensure_out()
    path = os.path.join(OUT, name)
    df.to_csv(path, index=False)
    return path


def _load_forecast() -> pd.DataFrame:
    return pd.read_parquet(PATHS["forecast"])


def _load_actuals() -> pd.DataFrame:
    """Panel actual incident counts keyed (corridor_id, date, shift_id)."""
    p = pd.read_parquet(PATHS["panel"])
    p = p[["corridor_id", "date", "shift_id", "n_incidents"]].copy()
    p["date"] = pd.to_datetime(p["date"]).dt.strftime("%Y-%m-%d")
    return p


def _merge_pred_actual() -> pd.DataFrame:
    f = _load_forecast()
    f["date"] = pd.to_datetime(f["date"]).dt.strftime("%Y-%m-%d")
    a = _load_actuals()
    return f.merge(a, on=["corridor_id", "date", "shift_id"], how="left")


def _corridors() -> pd.DataFrame:
    return pd.read_csv(PATHS["corridors"])


def _gini(x: np.ndarray) -> float:
    """Gini coefficient of a non-negative vector (0 = perfectly equal)."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if x.size == 0:
        return float("nan")
    if np.all(x == 0):
        return 0.0
    x = np.sort(np.clip(x, 0, None))
    n = x.size
    cum = np.cumsum(x)
    return float((n + 1 - 2 * np.sum(cum) / cum[-1]) / n)


# --------------------------------------------------------------------------- #
# 1. Forecast report
# --------------------------------------------------------------------------- #
def forecast_report() -> dict:
    """Bar chart of model vs baselines (Poisson deviance + Precision@K), a
    calibration plot, and a printed/saved PICP. Reads metrics.json for the
    walk-forward baseline comparison (the honest held-out numbers) and the
    forecast/panel merge for the calibration curve.
    """
    _ensure_out()
    with open(PATHS["metrics"]) as f:
        M = json.load(f)
    wf = M["walk_forward"]
    bl = M["baselines"]

    # ---- (a) model-vs-baselines bar chart ----
    names = ["model"] + list(bl.keys())
    dev = [wf["poisson_dev"]] + [bl[b]["poisson_dev"] for b in bl]
    prec = [wf["precision_at_k"]] + [bl[b]["precision_at_k"] for b in bl]

    fig, axes = plt.subplots(1, 2, figsize=(11, 4.2))
    colors = ["#2b6cb0"] + ["#a0aec0"] * (len(names) - 1)
    axes[0].bar(names, dev, color=colors)
    axes[0].set_title("Poisson deviance (lower = better)")
    axes[0].set_ylabel("mean Poisson deviance")
    axes[0].tick_params(axis="x", rotation=20)
    for i, v in enumerate(dev):
        axes[0].text(i, v, f"{v:.3f}", ha="center", va="bottom", fontsize=8)

    axes[1].bar(names, prec, color=colors)
    axes[1].set_title(f"Precision@{Cfg().k_top} (higher = better)")
    axes[1].set_ylabel("precision@k")
    axes[1].tick_params(axis="x", rotation=20)
    for i, v in enumerate(prec):
        axes[1].text(i, v, f"{v:.3f}", ha="center", va="bottom", fontsize=8)
    fig.suptitle("Forecast skill vs baselines (walk-forward held-out)")
    p_bar = _save_fig(fig, "forecast_vs_baselines.png")

    # save the table too
    tbl = pd.DataFrame({"method": names, "poisson_dev": dev,
                        f"precision_at_{Cfg().k_top}": prec})
    p_tbl = _save_csv(tbl, "forecast_vs_baselines.csv")

    # ---- (b) calibration plot (binned predicted vs observed mean count) ----
    m = _merge_pred_actual().dropna(subset=["n_incidents"])
    p_cal = None
    if len(m):
        m = m.copy()
        # decile bins of predicted rate
        try:
            m["bin"] = pd.qcut(m["lambda_point"], q=10, duplicates="drop")
        except ValueError:
            m["bin"] = pd.cut(m["lambda_point"], bins=10)
        cal = m.groupby("bin", observed=True).agg(
            pred=("lambda_point", "mean"), obs=("n_incidents", "mean"),
            n=("n_incidents", "size")).reset_index(drop=True)
        fig2, ax = plt.subplots(figsize=(5.2, 5))
        lim = max(cal["pred"].max(), cal["obs"].max()) * 1.05
        ax.plot([0, lim], [0, lim], "--", color="#cbd5e0", label="ideal")
        ax.scatter(cal["pred"], cal["obs"], s=40, color="#2b6cb0")
        ax.set_xlabel("mean predicted rate (lambda_point)")
        ax.set_ylabel("mean observed incidents")
        ax.set_title("Calibration (decile bins)")
        ax.legend()
        p_cal = _save_fig(fig2, "forecast_calibration.png")
        _save_csv(cal, "forecast_calibration.csv")

    picp_val = M.get("picp_0.90", float("nan"))
    print(f"[forecast_report] PICP@0.90 = {picp_val:.4f} "
          f"(target 0.90); model poisson_dev={wf['poisson_dev']:.4f} "
          f"beats_all={M.get('beats_all_baselines_poisson_dev')}")
    return {"bar": p_bar, "table": p_tbl, "calibration": p_cal, "picp": picp_val}


# --------------------------------------------------------------------------- #
# 2. Face validity (no-label)
# --------------------------------------------------------------------------- #
# Public, well-known coordinates of the named Bengaluru chokepoints. These are
# CITE-ONLY reference points for face-validity (never model inputs), per
# PS2_research.md Area U. The corridors in corridors.csv are named after the
# arterials/ORR segments that HOST these junctions, so a literal name-match is
# meaningless; we map each chokepoint to its nearest corridor centroid instead.
KNOWN_CHOKEPOINT_COORDS = {
    "Silk Board": (12.9172, 77.6228),
    "Hebbal": (13.0358, 77.5970),
    "KR Puram": (13.0070, 77.6960),
    "Tin Factory": (13.0118, 77.6610),
    "Mahadevapura": (12.9899, 77.6877),
    "Marathahalli": (12.9560, 77.7010),
    "Whitefield": (12.9698, 77.7500),
    "Sarjapur": (12.9009, 77.6874),
    "St John": (12.9300, 77.6210),
    "Bhattahalli": (13.0220, 77.7080),
}
CHOKEPOINT_MATCH_KM = 3.0  # a chokepoint "belongs" to a corridor within this radius


def _name_matches(name: str) -> bool:
    nm = str(name).lower()
    return any(ck.lower() in nm or nm in ck.lower() for ck in KNOWN_CHOKEPOINTS)


def _chokepoint_host_corridors(corridors: pd.DataFrame,
                               max_km: float = CHOKEPOINT_MATCH_KM) -> dict:
    """Map each known chokepoint to its nearest corridor centroid (haversine).
    Returns {chokepoint: (corridor_id, name, dist_km)} for matches within max_km.
    """
    from src.diversion import haversine_km  # reuse the single haversine impl
    out = {}
    for ck, (la, lo) in KNOWN_CHOKEPOINT_COORDS.items():
        best = None
        for _, r in corridors.iterrows():
            d = haversine_km(la, lo, float(r["lat"]), float(r["lon"]))
            if best is None or d < best[0]:
                best = (d, int(r["corridor_id"]), str(r["name"]))
        if best is not None and best[0] <= max_km:
            out[ck] = (best[1], best[2], round(best[0], 2))
    return out


def face_validity(k: int | None = None) -> dict:
    """Face-validity of the risk forecast, three honest checks:

    1. NAME-match of top-K corridor names vs config.KNOWN_CHOKEPOINTS (reported
       for completeness; ~0 because corridors are arterials, not junctions).
    2. GEOGRAPHIC chokepoint-host match: each known chokepoint mapped to its
       nearest corridor centroid (<= CHOKEPOINT_MATCH_KM); how many host
       corridors fall in the predicted top-K. This is the meaningful check.
    3. DATA-DRIVEN match: top-K predicted vs top-K by ACTUAL incident totals
       (purely internal, no external labels).
    Writes a hit table + a risk-coloured scatter map.
    """
    _ensure_out()
    k = k or Cfg().k_top
    fc = _load_forecast()
    corr_df = _corridors()
    corr = corr_df.set_index("corridor_id")

    risk = fc.groupby("corridor_id")["lambda_upper"].mean().sort_values(ascending=False)
    topk_ids = risk.head(k).index.tolist()
    top_set = set(topk_ids)

    # geographic chokepoint -> host corridor map
    host_map = _chokepoint_host_corridors(corr_df)
    host_ids = set(v[0] for v in host_map.values())
    # which chokepoints' host corridor is in the predicted top-K
    geo_hits = {ck: v for ck, v in host_map.items() if v[0] in top_set}
    n_geo_hits = len(set(v[0] for v in geo_hits.values()))
    n_hosts = len(host_ids)

    rows = []
    for cid in topk_ids:
        name = corr.loc[cid, "name"]
        hosted = [ck for ck, v in host_map.items() if v[0] == cid]
        rows.append({
            "rank": len(rows) + 1,
            "corridor_id": int(cid),
            "name": name,
            "mean_lambda_upper": round(float(risk.loc[cid]), 3),
            "name_matches_chokepoint": bool(_name_matches(name)),
            "hosts_known_chokepoint": ", ".join(hosted) if hosted else "",
        })
    hit_tbl = pd.DataFrame(rows)
    n_known_hits = int(hit_tbl["name_matches_chokepoint"].sum())

    # data-driven hit: top-K predicted vs top-K by actual total incidents
    a = _load_actuals().groupby("corridor_id")["n_incidents"].sum()
    topk_actual = set(a.sort_values(ascending=False).head(k).index.tolist())
    n_actual_hits = len(set(topk_ids) & topk_actual)

    p_tbl = _save_csv(hit_tbl, "face_validity_hits.csv")
    # also persist the chokepoint->corridor mapping table
    map_rows = [{"chokepoint": ck, "host_corridor_id": v[0],
                 "host_corridor": v[1], "dist_km": v[2],
                 "in_topk": v[0] in top_set} for ck, v in host_map.items()]
    _save_csv(pd.DataFrame(map_rows), "face_validity_chokepoint_map.csv")

    # ---- risk-coloured scatter map (all corridors; top-K starred;
    #      known chokepoints overlaid as blue X with labels) ----
    rmean = fc.groupby("corridor_id")["lambda_upper"].mean()
    cc = corr_df.copy()
    cc["risk"] = cc["corridor_id"].map(rmean)
    fig, ax = plt.subplots(figsize=(7.6, 6.8))
    sc = ax.scatter(cc["lon"], cc["lat"], c=cc["risk"], cmap="YlOrRd",
                    s=90, edgecolor="#444", linewidth=0.5, zorder=2)
    for _, r in cc.iterrows():
        is_top = int(r["corridor_id"]) in top_set
        ax.annotate(
            str(r["name"]), (r["lon"], r["lat"]),
            fontsize=(8 if is_top else 6),
            fontweight=("bold" if is_top else "normal"),
            color=("#7b341e" if is_top else "#555"),
            xytext=(3, 3), textcoords="offset points", zorder=4)
        if is_top:
            ax.scatter([r["lon"]], [r["lat"]], marker="*", s=240,
                       color="none", edgecolor="#7b341e", linewidth=1.4, zorder=3)
    # overlay the known chokepoints (cite-only reference points)
    for ck, (la, lo) in KNOWN_CHOKEPOINT_COORDS.items():
        ax.scatter([lo], [la], marker="x", s=70, color="#2b6cb0",
                   linewidth=1.6, zorder=5)
        ax.annotate(ck, (lo, la), fontsize=6, color="#2b6cb0",
                    xytext=(2, -8), textcoords="offset points", zorder=5)
    fig.colorbar(sc, ax=ax, label="mean lambda_upper (risk)")
    ax.set_xlabel("longitude")
    ax.set_ylabel("latitude")
    ax.set_title(f"Corridor risk map — top-{k} starred; known chokepoints (blue x)\n"
                 f"{n_geo_hits}/{n_hosts} chokepoint-host corridors in top-{k}")
    p_map = _save_fig(fig, "face_validity_map.png")

    print(f"[face_validity] top-{k} predicted corridors: "
          f"{[corr.loc[c, 'name'] for c in topk_ids]}")
    print(f"[face_validity] GEOGRAPHIC chokepoint hits: {n_geo_hits} of {n_hosts} "
          f"host corridors in top-{k} (<= {CHOKEPOINT_MATCH_KM} km map). "
          f"hosts={sorted(host_ids)}; hit chokepoints={sorted(geo_hits.keys())}")
    print(f"[face_validity] NAME-match hits: {n_known_hits} of {k} "
          f"(expected ~0 — corridors are arterials, not junction names)")
    print(f"[face_validity] DATA-DRIVEN hits (top-{k} pred in top-{k} actual): "
          f"{n_actual_hits} of {k}")
    return {"table": p_tbl, "map": p_map, "n_known_hits": n_known_hits,
            "n_geo_hits": n_geo_hits, "n_hosts": n_hosts,
            "n_actual_hits": n_actual_hits, "k": k}


# --------------------------------------------------------------------------- #
# 3. Ablation table
# --------------------------------------------------------------------------- #
def ablation_table(fast: bool = False) -> dict:
    """Drop each feature group in turn (src.experiment.ablate) and tabulate the
    skill drop. A positive delta_poisson_dev means removing that group HURT the
    model (so the group is load-bearing). Full-data by default (~30s, the
    headline credibility table); pass fast=True for a 120-day-subsample dev loop.
    """
    _ensure_out()
    from src.experiment import run_experiment, ablate

    base_cfg = Cfg(dev_subsample=120) if fast else Cfg()
    full = run_experiment(base_cfg)
    drops = ablate(base_cfg)

    rows = []
    for d in drops:
        rows.append({
            "dropped_group": d["dropped"],
            "poisson_dev": round(d["poisson_dev"], 4),
            "precision_at_k": round(d["precision_at_k"], 4),
            "delta_poisson_dev_vs_full": round(d["poisson_dev"] - full["poisson_dev"], 4),
            "delta_precision_vs_full": round(d["precision_at_k"] - full["precision_at_k"], 4),
        })
    tbl = pd.DataFrame(rows).sort_values("delta_poisson_dev_vs_full", ascending=False)
    # prepend the full-model reference row
    ref = pd.DataFrame([{
        "dropped_group": "(none) FULL", "poisson_dev": round(full["poisson_dev"], 4),
        "precision_at_k": round(full["precision_at_k"], 4),
        "delta_poisson_dev_vs_full": 0.0, "delta_precision_vs_full": 0.0}])
    tbl = pd.concat([ref, tbl], ignore_index=True)
    p_tbl = _save_csv(tbl, "ablation_table.csv")

    # bar of deltas
    plot_df = tbl[tbl["dropped_group"] != "(none) FULL"]
    fig, ax = plt.subplots(figsize=(7.5, 4.2))
    ax.barh(plot_df["dropped_group"], plot_df["delta_poisson_dev_vs_full"],
            color="#2b6cb0")
    ax.axvline(0, color="#888", linewidth=0.8)
    ax.set_xlabel("delta Poisson deviance vs full (positive = group is load-bearing)")
    ax.set_title("Feature-group ablation")
    p_fig = _save_fig(fig, "ablation_table.png")

    print("[ablation_table] full poisson_dev=%.4f; per-group delta (drop):" % full["poisson_dev"])
    for _, r in plot_df.iterrows():
        print(f"    drop {r['dropped_group']:<9} -> dev {r['poisson_dev']:.4f} "
              f"(delta {r['delta_poisson_dev_vs_full']:+.4f})")
    return {"table": p_tbl, "fig": p_fig}


# --------------------------------------------------------------------------- #
# 4. Allocation report (GUARDED)
# --------------------------------------------------------------------------- #
def _allocation_is_valid(n_expected: int = 21) -> tuple[bool, str]:
    if not os.path.exists(PATHS["allocation"]):
        return False, "artifacts/allocation.parquet missing"
    try:
        a = pd.read_parquet(PATHS["allocation"])
    except Exception as e:  # pragma: no cover
        return False, f"allocation.parquet unreadable: {e}"
    n = a["corridor_id"].nunique() if "corridor_id" in a.columns else 0
    if n < n_expected:
        return False, (f"allocation.parquet has {n} corridors "
                       f"(expected {n_expected}) — looks like a stub")
    return True, ""


def allocation_report() -> dict:
    """Pareto coverage-vs-response across p + Gini of coverage. GUARDED: only
    builds figures if allocation.parquet covers all 21 corridors; otherwise
    writes a note and returns {status:'pending'} so the pack still completes.
    """
    _ensure_out()
    n_corr = _load_forecast()["corridor_id"].nunique()
    ok, why = _allocation_is_valid(n_corr)
    if not ok:
        note = (f"ALLOCATION REPORT PENDING INTEGRATION RE-RUN.\n{why}.\n"
                f"This figure is produced once Agent 2 writes the full "
                f"{n_corr}-corridor allocation.parquet (currently a stub). "
                f"The evaluate pipeline guards this step and continues.\n")
        path = os.path.join(OUT, "allocation_report_PENDING.txt")
        with open(path, "w") as f:
            f.write(note)
        print(f"[allocation_report] PENDING -> {why}")
        return {"status": "pending", "note": path}

    a = pd.read_parquet(PATHS["allocation"])
    summary = {}
    if os.path.exists(PATHS["allocation_summary"]):
        with open(PATHS["allocation_summary"]) as f:
            summary = json.load(f)
    p_star = int(a["p"].max())
    p_values = sorted(a["p"].unique().tolist())

    # ---- coverage-vs-response-time frontier ----
    # Prefer a true Pareto across the unit budget p when several p are present;
    # otherwise plot the method frontier (optimized vs each baseline) from the
    # summary sim_table, which is the honest coverage-vs-response comparison.
    sim = summary.get("sim_table", {})
    if len(p_values) > 1:
        grp = a.groupby("p").agg(coverage_pct=("covered", "mean"),
                                 exp_resp_min=("exp_resp_min", "mean")).reset_index()
        fig, ax = plt.subplots(figsize=(6.2, 4.8))
        ax.plot(grp["exp_resp_min"], grp["coverage_pct"] * 100, "o-", color="#2b6cb0")
        for _, r in grp.iterrows():
            ax.annotate(f"p={int(r['p'])}", (r["exp_resp_min"], r["coverage_pct"] * 100),
                        fontsize=8, xytext=(4, 4), textcoords="offset points")
        ax.set_title("Allocation Pareto: coverage vs response time across p")
        _save_csv(grp, "allocation_pareto.csv")
    else:
        fig, ax = plt.subplots(figsize=(6.4, 4.8))
        rows = []
        for name, d in sim.items():
            rows.append({"method": name, "coverage_pct": d.get("coverage_pct"),
                         "exp_resp_min": d.get("exp_resp_min")})
        fr = pd.DataFrame(rows)
        for _, r in fr.iterrows():
            is_opt = r["method"] == "optimized"
            ax.scatter(r["exp_resp_min"], r["coverage_pct"],
                       s=(150 if is_opt else 80),
                       color=("#2b6cb0" if is_opt else "#a0aec0"),
                       marker=("*" if is_opt else "o"), zorder=3)
            ax.annotate(r["method"], (r["exp_resp_min"], r["coverage_pct"]),
                        fontsize=8, xytext=(5, 3), textcoords="offset points")
        ax.set_title(f"Coverage vs response-time frontier (p={p_star})")
        _save_csv(fr, "allocation_pareto.csv")
    ax.set_xlabel("expected response time (min)")
    ax.set_ylabel("coverage (%)")
    p_pareto = _save_fig(fig, "allocation_pareto.png")

    # ---- baseline-beats bar (optimized vs random / volume / mclp / no_action) ----
    p_beats = None
    vb = summary.get("vs_baselines", {})
    if vb:
        opt_cov = summary.get("coverage_pct", float(a["covered"].mean()) * 100)
        names = ["optimized"] + list(vb.keys())
        covs = [opt_cov] + [vb[b] for b in vb]
        figb, axb = plt.subplots(figsize=(6.6, 4.2))
        colors = ["#2b6cb0"] + ["#a0aec0"] * (len(names) - 1)
        axb.bar(names, covs, color=colors)
        for i, v in enumerate(covs):
            axb.text(i, v, f"{v:.1f}", ha="center", va="bottom", fontsize=8)
        axb.set_ylabel("coverage (%)")
        axb.set_title("Placement vs baselines (coverage %)")
        axb.tick_params(axis="x", rotation=15)
        p_beats = _save_fig(figb, "allocation_baseline_beats.png")
        _save_csv(pd.DataFrame({"method": names, "coverage_pct": covs}),
                  "allocation_baseline_beats.csv")

    # ---- Gini + Lorenz of per-corridor coverage at the operating p ----
    sub = a[a["p"] == p_star]
    cov_by_corr = sub.groupby("corridor_id")["covered"].mean().to_numpy()
    units_by_corr = sub.groupby("corridor_id")["units"].sum().to_numpy()
    gini_cov = _gini(cov_by_corr)
    gini_units = _gini(units_by_corr)

    # Lorenz curve of coverage equity
    xs = np.sort(cov_by_corr)
    cum = np.concatenate([[0], np.cumsum(xs)]) / (xs.sum() if xs.sum() else 1)
    frac = np.linspace(0, 1, len(cum))
    figl, axl = plt.subplots(figsize=(5.2, 5))
    axl.plot([0, 1], [0, 1], "--", color="#cbd5e0", label="equality")
    axl.plot(frac, cum, "-o", color="#2b6cb0", ms=3,
             label=f"coverage (Gini={gini_cov:.3f})")
    axl.set_xlabel("cumulative share of corridors")
    axl.set_ylabel("cumulative share of coverage")
    axl.set_title("Coverage equity (Lorenz curve)")
    axl.legend()
    p_lorenz = _save_fig(figl, "allocation_equity_lorenz.png")

    gini_tbl = pd.DataFrame([{
        "p": p_star,
        "gini_coverage": round(gini_cov, 4),
        "gini_units": round(gini_units, 4),
        "summary_gini": summary.get("gini", float("nan")),
        "coverage_pct": round(float(sub["covered"].mean()) * 100, 2),
        "expected_coverage_pct": summary.get("expected_coverage_pct", float("nan")),
        "exp_resp_min": round(float(sub["exp_resp_min"].mean()), 3),
    }])
    p_gini = _save_csv(gini_tbl, "allocation_gini.csv")

    # remove any stale PENDING note now that the real allocation is present
    stale = os.path.join(OUT, "allocation_report_PENDING.txt")
    if os.path.exists(stale):
        os.remove(stale)

    beats_txt = ", ".join(f"{k}={v:.1f}" for k, v in vb.items())
    print(f"[allocation_report] coverage={gini_tbl.loc[0,'coverage_pct']}% "
          f"exp_resp={gini_tbl.loc[0,'exp_resp_min']}min "
          f"Gini(coverage)@p={p_star}={gini_cov:.3f}; vs baselines: {beats_txt}")
    return {"status": "ok", "pareto": p_pareto, "gini": p_gini,
            "baseline_beats": p_beats, "lorenz": p_lorenz}


# --------------------------------------------------------------------------- #
# Run the whole pack
# --------------------------------------------------------------------------- #
def run_all_reports(fast_ablation: bool = False) -> dict:
    _ensure_out()
    res = {}
    print("=" * 70)
    res["forecast"] = forecast_report()
    print("-" * 70)
    res["face_validity"] = face_validity()
    print("-" * 70)
    res["allocation"] = allocation_report()
    print("-" * 70)
    res["ablation"] = ablation_table(fast=fast_ablation)
    print("=" * 70)
    print(f"[evaluate] wrote outputs to {OUT}:")
    for f in sorted(os.listdir(OUT)):
        print("   ", f)
    return res


if __name__ == "__main__":
    run_all_reports(fast_ablation=False)
