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


def finalize(cfg: Cfg) -> None:
    panel = build_panel(cfg)
    X, y, exposure, meta = build_features(panel, cfg)

    best_obj, best_scores, all_scores = _pick_objective(X, y, exposure, meta, cfg)
    cfg_best = replace(cfg, objective=best_obj)

    # train point model on FULL data
    model = M.fit_model(X, y, exposure, cfg_best)
    lambda_point = M.predict(model, X, exposure)

    # conformal upper (robust demand). Fall back to a Poisson-quantile heuristic
    # only if the conformal machinery fails entirely.
    try:
        lower, upper, picp_val = _conformal_full(X, y, exposure, meta, cfg_best, alpha=0.1)
        # robust upper for the optimizer: never below the point estimate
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

    # write model.pkl
    with open(PATHS["model"], "wb") as f:
        pickle.dump({"model": model, "objective": best_obj, "cfg": asdict(cfg_best),
                     "blend_w": M.BLEND_W}, f)

    # write metrics.json (scorecard + baseline comparison + PICP)
    metrics = {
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
    }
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
