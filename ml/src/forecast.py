"""finalize(cfg): pick best objective by walk-forward poisson_dev, train on full
data, attach conformal upper bound, write the central contract artifacts.

Outputs:
  artifacts/forecast.parquet  (corridor_id, date, shift_id, lambda_point, lambda_upper)
  artifacts/model.pkl         (trained full-data booster + metadata)
  artifacts/metrics.json      (scorecard + baseline comparison + PICP)

forecast.parquet is THE handoff to the OR / diversion / dashboard layers.
"""
from __future__ import annotations

import json
import pickle
from dataclasses import asdict, replace

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg
from src.data_prep import build_panel
from src.features import build_features
from src.splits import make_splits
from src.metrics import metric_fn, picp
from src.experiment import walk_forward
import src.models as M
from src import contracts as C


def _pick_objective(X, y, exposure, meta, cfg) -> tuple[str, dict, dict]:
    """Walk-forward both objectives; pick the lower poisson_dev. Returns
    (best_objective, best_scores, all_scores_by_objective).
    """
    splits = make_splits(meta["date"].to_numpy(), cfg)
    results = {}
    for obj in ("poisson", "tweedie"):
        results[obj] = walk_forward(X, y, exposure, meta, replace(cfg, objective=obj), splits)
    best = min(results, key=lambda o: results[o]["poisson_dev"])
    return best, results[best], results


def _holdout_picp(X, y, exposure, meta, cfg, alpha=0.1) -> float:
    """Honest held-out PICP: walk the last folds, fit conformal on
    train[:80%]/conformalize train[80%:], measure coverage on the unseen TEST
    block. Averaged. This reflects true coverage, unlike in-sample.
    """
    splits = make_splits(meta["date"].to_numpy(), cfg)
    covs = []
    for tr, te in splits[max(0, len(splits) - 3):]:
        trd = np.sort(pd.to_datetime(meta.iloc[tr]["date"]).unique())
        if len(trd) < 5:
            continue
        ccut = trd[int(len(trd) * 0.8)]
        istr = pd.to_datetime(meta.iloc[tr]["date"]).to_numpy()
        tri = np.asarray(tr)
        fit = tri[istr < ccut]
        conf = tri[istr >= ccut]
        if len(conf) < 50 or len(fit) < 50:
            continue
        _, lo, up = M.conformal_interval(
            X.iloc[fit], y.iloc[fit], X.iloc[conf], y.iloc[conf], X.iloc[te], cfg, alpha=alpha
        )
        covs.append(picp(y.iloc[te].to_numpy(), lo, up))
    return float(np.mean(covs)) if covs else float("nan")


def _conformal_full(X, y, exposure, meta, cfg, alpha=0.1):
    """Fit conformal on a time-ordered fit/conformalize split of ALL data and
    predict intervals for every row (the robust-demand upper bound for the
    contract). PICP is reported separately via held-out folds (_holdout_picp).
    """
    dates = np.sort(pd.to_datetime(meta["date"]).unique())
    ccut = dates[int(len(dates) * 0.8)]
    is_conf = pd.to_datetime(meta["date"]).to_numpy() >= ccut
    fit_idx = np.where(~is_conf)[0]
    conf_idx = np.where(is_conf)[0]

    _, lower, upper = M.conformal_interval(
        X.iloc[fit_idx], y.iloc[fit_idx],
        X.iloc[conf_idx], y.iloc[conf_idx],
        X, cfg, alpha=alpha,
    )
    picp_val = _holdout_picp(X, y, exposure, meta, cfg, alpha=alpha)
    return lower, upper, float(picp_val)


def _sweep_blend_w(X, y, exposure, meta, cfg, candidates=(0.0, 0.3, 0.6, 1.0)) -> tuple[float, dict]:
    """Pick BLEND_W minimising walk-forward poisson_dev on the EXISTING splits.

    M.predict reads M.BLEND_W as a module global, so we temporarily set it per
    candidate and re-run walk_forward on the SAME (time-ordered) splits. Returns
    (best_w, {w: poisson_dev}). Restores M.BLEND_W to its original on exit.
    """
    splits = make_splits(meta["date"].to_numpy(), cfg)
    orig = M.BLEND_W
    devs = {}
    try:
        for w in candidates:
            M.BLEND_W = float(w)
            devs[float(w)] = float(walk_forward(X, y, exposure, meta, cfg, splits)["poisson_dev"])
    finally:
        M.BLEND_W = orig
    best_w = min(devs, key=devs.get)
    return best_w, devs


def _fit_calibrator_fold(X, y, exposure, meta, cfg):
    """Fit the isotonic calibrator LEAKAGE-SAFE on a PAST time fold only.

    Reuses the same time boundary as _conformal_full: train a point model on the
    FIT fold (first 80% of dates), predict raw (uncalibrated) lambda_point on that
    SAME fit fold, and fit isotonic on (raw_fit -> y_fit). The calibrator never
    sees the conformal/future block. Returns the fitted IsotonicRegression (or
    None) plus the date cut used.
    """
    dates = np.sort(pd.to_datetime(meta["date"]).unique())
    ccut = dates[int(len(dates) * 0.8)]
    is_conf = pd.to_datetime(meta["date"]).to_numpy() >= ccut
    fit_idx = np.where(~is_conf)[0]

    Xf, yf, ef = X.iloc[fit_idx], y.iloc[fit_idx], exposure.iloc[fit_idx]
    fold_model = M.fit_model(Xf, yf, ef, cfg)
    raw_fit = M.predict(fold_model, Xf, ef)  # uses current M.BLEND_W (already swept)
    calibrator = M.fit_calibrator(raw_fit, yf.to_numpy())
    return calibrator, ccut


def _calibration_diagnostics(raw_point, recal_point, y, n_bins=10) -> dict:
    """Bin-table MAE before vs after recalibration + calibration slope (obs~pred).

    Bins by RAW predicted lambda (quantile bins). For each bin reports mean raw
    pred, mean recal pred, mean obs, and |pred-obs| MAE before/after. Slope is the
    OLS slope of obs on pred (1.0 = perfectly calibrated; <1 over-predicts).
    """
    rp = np.asarray(raw_point, dtype=float).ravel()
    cp = np.asarray(recal_point, dtype=float).ravel()
    yy = np.asarray(y, dtype=float).ravel()

    def _slope(pred):
        p = np.asarray(pred, dtype=float).ravel()
        if np.std(p) < 1e-12:
            return float("nan")
        b1, b0 = np.polyfit(p, yy, 1)
        return float(b1)

    try:
        edges = np.unique(np.quantile(rp, np.linspace(0, 1, n_bins + 1)))
        binid = np.clip(np.digitize(rp, edges[1:-1]), 0, len(edges) - 2)
    except Exception:
        binid = np.zeros_like(rp, dtype=int)

    table = []
    mae_before, mae_after = [], []
    for b in np.unique(binid):
        m = binid == b
        obs = float(np.mean(yy[m]))
        praw = float(np.mean(rp[m]))
        prec = float(np.mean(cp[m]))
        table.append({
            "bin": int(b), "n": int(m.sum()),
            "mean_pred_raw": round(praw, 4),
            "mean_pred_recal": round(prec, 4),
            "mean_obs": round(obs, 4),
            "abs_err_before": round(abs(praw - obs), 4),
            "abs_err_after": round(abs(prec - obs), 4),
        })
        mae_before.append(abs(praw - obs))
        mae_after.append(abs(prec - obs))

    return {
        "bin_table": table,
        "bin_mae_before": round(float(np.mean(mae_before)), 4) if mae_before else None,
        "bin_mae_after": round(float(np.mean(mae_after)), 4) if mae_after else None,
        "calibration_slope_before": round(_slope(rp), 4),
        "calibration_slope_after": round(_slope(cp), 4),
        "n_bins": int(len(table)),
        "note": "bins by raw predicted lambda (quantile); slope=OLS obs~pred (1.0=ideal)",
    }


def finalize(cfg: Cfg) -> None:
    panel = build_panel(cfg)
    X, y, exposure, meta = build_features(panel, cfg)

    best_obj, best_scores, all_scores = _pick_objective(X, y, exposure, meta, cfg)
    cfg_best = replace(cfg, objective=best_obj)

    # sweep BLEND_W on the existing walk-forward, set the module global before the
    # final fit so M.predict picks up the best value everywhere downstream.
    best_w, blend_devs = _sweep_blend_w(X, y, exposure, meta, cfg_best)
    M.BLEND_W = float(best_w)

    # train point model on FULL data
    model = M.fit_model(X, y, exposure, cfg_best)
    raw_lambda_point = M.predict(model, X, exposure)

    # isotonic recalibration fit LEAKAGE-SAFE on a PAST time fold only, then
    # applied to ALL rows. lambda_point now = recalibrated point.
    calibrator, _cal_cut = _fit_calibrator_fold(X, y, exposure, meta, cfg_best)
    lambda_point = M.apply_calibrator(calibrator, raw_lambda_point)
    calib_diag = _calibration_diagnostics(raw_lambda_point, lambda_point, y.to_numpy())

    # conformal upper (robust demand). Fall back to a Poisson-quantile heuristic
    # only if the conformal machinery fails entirely.
    try:
        lower, upper, picp_val = _conformal_full(X, y, exposure, meta, cfg_best, alpha=0.1)
        # robust upper for the optimizer: never below the (recalibrated) point estimate
        lambda_upper = np.maximum(np.ceil(upper), np.ceil(lambda_point))
    except Exception as e:  # pragma: no cover
        picp_val = float("nan")
        lambda_upper = np.ceil(lambda_point + 1.64 * np.sqrt(np.clip(lambda_point, 1e-6, None)))

    # write forecast.parquet
    out = meta.copy()
    out["lambda_point"] = np.clip(lambda_point, 0.0, None)
    out["lambda_upper"] = np.clip(lambda_upper, 0.0, None)
    out = out[C.FORECAST_COLS].sort_values(["corridor_id", "date", "shift_id"]).reset_index(drop=True)
    C.check_cols(out, C.FORECAST_COLS, "forecast.parquet")
    out["date"] = pd.to_datetime(out["date"]).dt.strftime("%Y-%m-%d")
    out.to_parquet(PATHS["forecast"], index=False)

    # write model.pkl (now carries the fitted isotonic calibrator)
    with open(PATHS["model"], "wb") as f:
        pickle.dump({"model": model, "objective": best_obj, "cfg": asdict(cfg_best),
                     "blend_w": M.BLEND_W, "calibrator": calibrator}, f)

    # write metrics.json (scorecard + baseline comparison + PICP). Read-merge-write
    # so additive keys from other layers (e.g. "severity") are PRESERVED.
    metrics = {}
    try:
        with open(PATHS["metrics"]) as f:
            metrics = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        metrics = {}
    metrics.update({
        "best_objective": best_obj,
        "walk_forward": {
            "poisson_dev": best_scores["poisson_dev"],
            "mae": best_scores["mae"],
            "rmse": best_scores["rmse"],
            "precision_at_k": best_scores["precision_at_k"],
            "pai": best_scores["pai"],
            "pei": best_scores["pei"],
            "n_folds": best_scores["n_folds"],
            "n_test_rows": best_scores["n_test_rows"],
        },
        "baselines": {
            "seasonal_naive": {
                "poisson_dev": best_scores["seasonal_naive_poisson_dev"],
                "precision_at_k": best_scores["seasonal_naive_precision_at_k"],
            },
            "hist_mean": {
                "poisson_dev": best_scores["hist_mean_poisson_dev"],
                "precision_at_k": best_scores["hist_mean_precision_at_k"],
            },
            "uniform": {
                "poisson_dev": best_scores["uniform_poisson_dev"],
                "precision_at_k": best_scores["uniform_precision_at_k"],
            },
        },
        "beats_all_baselines_poisson_dev": bool(
            best_scores["beats_seasonal_dev"] and best_scores["beats_histmean_dev"]
            and best_scores["beats_uniform_dev"]
        ),
        "beats_all_baselines_precision_at_k": bool(
            best_scores["beats_seasonal_prec"] and best_scores["beats_histmean_prec"]
            and best_scores["beats_uniform_prec"]
        ),
        "picp_0.90": picp_val,
        "all_objectives": {o: {"poisson_dev": s["poisson_dev"],
                               "precision_at_k": s["precision_at_k"]}
                           for o, s in all_scores.items()},
        "n_corridors": int(out["corridor_id"].nunique()),
        "n_dates": int(out["date"].nunique()),
        "n_rows": int(len(out)),
        "blend_w": {
            "selected": float(M.BLEND_W),
            "candidates_poisson_dev": blend_devs,
            "note": "swept on existing walk-forward splits; min poisson_dev wins",
        },
        "calibration": {
            "method": "isotonic (increasing, out_of_bounds=clip)",
            "fit_fold": "past time fold only (first 80% of dates; conformal fit-fold)",
            "calibrator_fitted": bool(calibrator is not None),
            **calib_diag,
        },
    })
    with open(PATHS["metrics"], "w") as f:
        json.dump(metrics, f, indent=2)


if __name__ == "__main__":
    import time
    t = time.time()
    finalize(Cfg())
    print(f"[finalize] {time.time()-t:.1f}s")
    fc = pd.read_parquet(PATHS["forecast"])
    print("forecast rows", len(fc), "cols", list(fc.columns))
    print("corridors", fc["corridor_id"].nunique(), "dates", fc["date"].nunique(),
          "shifts", fc["shift_id"].nunique())
    m = json.load(open(PATHS["metrics"]))
    print("best_obj", m["best_objective"], "picp", round(m["picp_0.90"], 4))
    print("beats_dev", m["beats_all_baselines_poisson_dev"],
          "beats_prec", m["beats_all_baselines_precision_at_k"])
