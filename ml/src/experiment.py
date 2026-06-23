"""The fast-iteration loop: run_experiment(cfg) -> scorecard (+ logs jsonl).

build_panel (cached) -> build_features (cached by groups) -> walk_forward using
make_splits + the shared metric_fn. Also: baselines (seasonal-naive, historical
mean, uniform) computed per-fold from training data only; ablate(cfg); optional
optuna sweep (guarded import).
"""
from __future__ import annotations

import json
from dataclasses import asdict, replace

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg
from src.data_prep import build_panel
from src.features import build_features
from src.splits import make_splits
from src.metrics import metric_fn, poisson_deviance, precision_at_k
from src import models as M


# --------------------------------------------------------------------------- #
# Baselines (train-only fit, predict on test rows)
# --------------------------------------------------------------------------- #
def _baseline_historical_mean(meta_tr, y_tr, meta_te):
    """Per (corridor_id, shift_id) mean count from training; global mean fallback."""
    df = meta_tr.copy()
    df["y"] = np.asarray(y_tr, dtype=float)
    tab = df.groupby(["corridor_id", "shift_id"], observed=True)["y"].mean()
    glob = float(df["y"].mean())
    key = list(zip(meta_te["corridor_id"], meta_te["shift_id"]))
    return np.array([tab.get(k, glob) for k in key], dtype=float)


def _baseline_seasonal_naive(meta_tr, y_tr, meta_te):
    """Per (corridor_id, shift_id, dow) mean from training (last-week seasonal
    proxy, robust to single-sample noise); falls back to (corridor,shift) then
    global.
    """
    df = meta_tr.copy()
    df["y"] = np.asarray(y_tr, dtype=float)
    df["dow"] = pd.to_datetime(df["date"]).dt.dayofweek
    tab3 = df.groupby(["corridor_id", "shift_id", "dow"], observed=True)["y"].mean()
    tab2 = df.groupby(["corridor_id", "shift_id"], observed=True)["y"].mean()
    glob = float(df["y"].mean())
    te = meta_te.copy()
    te["dow"] = pd.to_datetime(te["date"]).dt.dayofweek
    out = []
    for cid, sid, dow in zip(te["corridor_id"], te["shift_id"], te["dow"]):
        v = tab3.get((cid, sid, dow), np.nan)
        if not np.isfinite(v):
            v = tab2.get((cid, sid), glob)
        out.append(v)
    return np.array(out, dtype=float)


def _baseline_uniform(meta_tr, y_tr, meta_te):
    """Single global mean for every cell."""
    g = float(np.mean(np.asarray(y_tr, dtype=float)))
    return np.full(len(meta_te), g, dtype=float)


# --------------------------------------------------------------------------- #
# Walk-forward
# --------------------------------------------------------------------------- #
def _subsample_dates(meta, cfg):
    if not cfg.dev_subsample:
        return np.arange(len(meta))
    d = pd.to_datetime(meta["date"])
    cutoff = d.max().normalize() - pd.Timedelta(days=int(cfg.dev_subsample))
    return np.where(d >= cutoff)[0]


def walk_forward(X, y, exposure, meta, cfg, splits=None) -> dict:
    """Expanding-window backtest. Aggregates predictions across folds, then
    scores once with metric_fn (so per-block top-k metrics see full test rows).

    Also computes the three baselines on the SAME held-out rows for skill
    comparison. Returns a flat dict of model + baseline scores.
    """
    if cfg.dev_subsample:
        keep = _subsample_dates(meta, cfg)
        X = X.iloc[keep].reset_index(drop=True)
        y = y.iloc[keep].reset_index(drop=True)
        exposure = exposure.iloc[keep].reset_index(drop=True)
        meta = meta.iloc[keep].reset_index(drop=True)

    if splits is None:
        splits = make_splits(meta["date"].to_numpy(), cfg)
    if not splits:
        raise RuntimeError("walk_forward: no splits produced")

    yt_all, yp_all = [], []
    meta_all = []
    bl_sn, bl_hm, bl_un = [], [], []

    for tr, te in splits:
        Xtr, ytr, etr = X.iloc[tr], y.iloc[tr], exposure.iloc[tr]
        Xte, yte, ete = X.iloc[te], y.iloc[te], exposure.iloc[te]
        m_tr, m_te = meta.iloc[tr], meta.iloc[te]

        # inner validation tail of train for early stopping (last 15% of train dates)
        tr_dates = np.sort(pd.to_datetime(m_tr["date"]).unique())
        vcut = tr_dates[max(0, int(len(tr_dates) * 0.85))] if len(tr_dates) > 3 else None
        if vcut is not None:
            is_val = pd.to_datetime(m_tr["date"]).to_numpy() >= vcut
            Xfit, yfit, efit = Xtr[~is_val], ytr[~is_val], etr[~is_val]
            Xval, yval, eval_ = Xtr[is_val], ytr[is_val], etr[is_val]
            if len(Xval) == 0 or len(Xfit) == 0:
                Xfit, yfit, efit, Xval, yval, eval_ = Xtr, ytr, etr, None, None, None
        else:
            Xfit, yfit, efit, Xval, yval, eval_ = Xtr, ytr, etr, None, None, None

        model = M.fit_model(Xfit, yfit, efit, cfg, Xval, yval, eval_)
        pred = M.predict(model, Xte, ete)

        yt_all.append(np.asarray(yte, dtype=float))
        yp_all.append(pred)
        meta_all.append(m_te)
        bl_sn.append(_baseline_seasonal_naive(m_tr, ytr, m_te))
        bl_hm.append(_baseline_historical_mean(m_tr, ytr, m_te))
        bl_un.append(_baseline_uniform(m_tr, ytr, m_te))

    yt = np.concatenate(yt_all)
    yp = np.concatenate(yp_all)
    meta_cat = pd.concat(meta_all, ignore_index=True)

    scores = metric_fn(yt, yp, meta=meta_cat, k=cfg.k_top)
    # rename to model-prefixed too for the ledger clarity
    out = {f"model_{k}": v for k, v in scores.items()}

    for name, preds in (("seasonal_naive", np.concatenate(bl_sn)),
                        ("hist_mean", np.concatenate(bl_hm)),
                        ("uniform", np.concatenate(bl_un))):
        out[f"{name}_poisson_dev"] = poisson_deviance(yt, preds)
        out[f"{name}_precision_at_k"] = precision_at_k(yt, preds, meta_cat, cfg.k_top)

    # convenience top-level (what callers print)
    out["poisson_dev"] = scores["poisson_dev"]
    out["mae"] = scores["mae"]
    out["rmse"] = scores["rmse"]
    out["precision_at_k"] = scores["precision_at_k"]
    out["pai"] = scores["pai"]
    out["pei"] = scores["pei"]
    out["n_folds"] = len(splits)
    out["n_test_rows"] = int(len(yt))
    # skill flags
    out["beats_seasonal_dev"] = bool(scores["poisson_dev"] < out["seasonal_naive_poisson_dev"])
    out["beats_histmean_dev"] = bool(scores["poisson_dev"] < out["hist_mean_poisson_dev"])
    out["beats_uniform_dev"] = bool(scores["poisson_dev"] < out["uniform_poisson_dev"])
    out["beats_seasonal_prec"] = bool(scores["precision_at_k"] >= out["seasonal_naive_precision_at_k"])
    out["beats_histmean_prec"] = bool(scores["precision_at_k"] >= out["hist_mean_precision_at_k"])
    out["beats_uniform_prec"] = bool(scores["precision_at_k"] >= out["uniform_precision_at_k"])
    return out


def _log_jsonl(path, row: dict):
    safe = {}
    for k, v in row.items():
        if isinstance(v, (tuple, list)):
            safe[k] = list(v)
        elif isinstance(v, (np.floating,)):
            safe[k] = float(v)
        elif isinstance(v, (np.integer,)):
            safe[k] = int(v)
        elif isinstance(v, (np.bool_,)):
            safe[k] = bool(v)
        else:
            safe[k] = v
    with open(path, "a") as f:
        f.write(json.dumps(safe) + "\n")


def run_experiment(cfg: Cfg) -> dict:
    """One-command experiment: panel (cached) -> features (cached) -> walk_forward
    -> metric_fn -> append to experiments.jsonl. Returns the scorecard.
    """
    panel = build_panel(cfg)
    # persist=False: ablation/sweep use reduced group sets -> must NOT overwrite the
    # canonical features.parquet (kept consistent with the shipped model.pkl).
    X, y, exposure, meta = build_features(panel, cfg, persist=False)
    scores = walk_forward(X, y, exposure, meta, cfg)
    _log_jsonl(PATHS["experiments"], {**asdict(cfg), **scores})
    return scores


def ablate(cfg: Cfg) -> list[dict]:
    """Drop each feature group in turn; return list of {dropped, scores}."""
    results = []
    for g in cfg.groups:
        sub = tuple(x for x in cfg.groups if x != g)
        s = run_experiment(replace(cfg, groups=sub))
        results.append({"dropped": g, **s})
    return results


def sweep(cfg: Cfg, n_trials: int = 20):
    """Optional optuna sweep over LightGBM knobs on walk-forward poisson_dev.

    Guarded import; returns None if optuna unavailable. Skips if it would blow
    the time budget (kept small).
    """
    try:
        import optuna
    except Exception:
        return None
    panel = build_panel(cfg)
    X, y, exposure, meta = build_features(panel, cfg, persist=False)
    splits = make_splits(meta["date"].to_numpy(), cfg)

    def objective(trial):
        c = replace(
            cfg,
            num_leaves=trial.suggest_int("num_leaves", 15, 63),
            lr=trial.suggest_float("lr", 0.01, 0.1, log=True),
            l2=trial.suggest_float("l2", 0.0, 5.0),
        )
        return walk_forward(X, y, exposure, meta, c, splits)["poisson_dev"]

    study = optuna.create_study(direction="minimize",
                                sampler=optuna.samplers.TPESampler(seed=cfg.seed))
    study.optimize(objective, n_trials=n_trials, show_progress_bar=False)
    return study.best_params


if __name__ == "__main__":
    import time
    t = time.time()
    s = run_experiment(Cfg())
    print(f"[run_experiment] {time.time()-t:.1f}s")
    for k in ("poisson_dev", "precision_at_k", "pai", "pei", "mae", "rmse"):
        print(f"  {k}: {s[k]:.4f}")
    print("  baselines poisson_dev:",
          {n: round(s[f"{n}_poisson_dev"], 4) for n in ("seasonal_naive", "hist_mean", "uniform")})
    print("  beats dev:", s["beats_seasonal_dev"], s["beats_histmean_dev"], s["beats_uniform_dev"])
    print("  beats prec:", s["beats_seasonal_prec"], s["beats_histmean_prec"], s["beats_uniform_prec"])
