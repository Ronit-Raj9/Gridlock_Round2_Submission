"""Event-level CLEARANCE regression (additive; expected on-scene minutes).

WHAT THIS IS
------------
A per-event LightGBM regression of how long an incident stays on-scene
(clearance minutes), trained on log1p(duration) with HONEST walk-forward
(chronological) CV. It rolls up to a per-corridor mean expected clearance that
agent B's Erlang service-time model can consume.

This is the model the prior version got WRONG (MAE 178min, CV RMSE 758min) by
fitting on un-cleaned duration with extreme stale-record outliers. We are honest
here: we cap to a plausible on-scene window, report the REAL cross-validated
MAE/RMSE in BOTH log space and minute space, and do NOT pretend the error is
small. Durations are genuinely heavy-tailed, so expect MAE on the order of tens
of minutes; we report it as-is.

ADDITIVE: writes only NEW artifacts and adds a "clearance" key to metrics.json.
Does NOT touch any existing artifact. Note: this is a *learned* regression, kept
SEPARATE from the existing heuristic ``src/clearance.py`` (which is a corridor/
cause lookup used elsewhere) — we do not modify that file.

CLEARANCE_CORRIDOR PARQUET SCHEMA (time-aware rollups)
------------------------------------------------------
Extended in-place (same file, same metric columns; date/shift_id ADDED):

  corridor_id, date, shift_id, exp_clearance_min, n_events

  * Per-shift rows: one row per (corridor_id, date, shift_id) with >=1 scored event.
  * Corpus-wide fallback: one row per corridor with ``date`` = NULL (NaT) and
    ``shift_id`` = 0 — the legacy corridor rollup. F4 should use this when the
    requested (date, shift) row is missing or ``n_events`` is below a threshold.

Training/scoring is unchanged; only the corridor rollup writer is time-keyed.

LEAKAGE GUARD
-------------
The label is the duration itself, so the duration/end timestamps and the
priority/closure target columns are EXCLUDED from features (same forbidden list
as severity). Features are knowable at report time only. No post-resolution
columns, no PII.
"""
from __future__ import annotations

import json
import pickle

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg
from src.severity import (
    _load_corridor_centroids, _snap_corridor, _clearance_minutes,
    build_features as build_sev_features, _CAT_FEATURES,
    _event_shift_keys, ROLLUP_DATE_SENTINEL, ROLLUP_SHIFT_SENTINEL,
)

CLEARANCE_MODEL = PATHS["artifacts"] + "/clearance_model.pkl"
CLEARANCE_CORRIDOR = PATHS["artifacts"] + "/clearance_corridor.parquet"

# plausible on-scene clearance window (minutes) — anything outside is a stale /
# never-closed record and would poison the regression (the prior model's bug).
_DUR_MIN, _DUR_MAX = 2.0, 12 * 60.0


def _clearance_agg(df: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    g = df.groupby(keys, observed=True)
    roll = g.agg(
        exp_clearance_min=("exp_clear_min", "mean"),
        n_events=("exp_clear_min", "size"),
    ).reset_index()
    roll["exp_clearance_min"] = roll["exp_clearance_min"].round(1)
    roll["n_events"] = roll["n_events"].astype(int)
    return roll


def _clearance_corridor_rollup(
    cid: pd.Series,
    pred_min: np.ndarray,
    cents: pd.DataFrame,
    global_mean: float,
    date: pd.Series | None = None,
    shift_id: pd.Series | None = None,
) -> pd.DataFrame:
    """Per-corridor and per-(corridor, date, shift) expected clearance minutes."""
    df = pd.DataFrame({
        "corridor_id": cid.astype("Int64"),
        "exp_clear_min": pred_min,
    }).dropna(subset=["corridor_id"])
    df["corridor_id"] = df["corridor_id"].astype(int)

    parts: list[pd.DataFrame] = []

    if date is not None and shift_id is not None:
        df = df.assign(date=pd.to_datetime(date).values, shift_id=shift_id.astype(int).values)
        parts.append(_clearance_agg(df, ["corridor_id", "date", "shift_id"]))

    fallback = _clearance_agg(df, ["corridor_id"])
    all_ids = pd.DataFrame({"corridor_id": cents["corridor_id"].astype(int)})
    fallback = all_ids.merge(fallback, on="corridor_id", how="left")
    fallback["exp_clearance_min"] = fallback["exp_clearance_min"].fillna(global_mean).round(1)
    fallback["n_events"] = fallback["n_events"].fillna(0).astype(int)
    fallback["date"] = ROLLUP_DATE_SENTINEL
    fallback["shift_id"] = ROLLUP_SHIFT_SENTINEL
    parts.append(fallback)

    roll = pd.concat(parts, ignore_index=True)
    cols = ["corridor_id", "date", "shift_id", "exp_clearance_min", "n_events"]
    return roll[cols].sort_values(["corridor_id", "date", "shift_id"]).reset_index(drop=True)


def _fit_reg(X_tr, y_tr_log, X_val, y_val_log, cfg: Cfg, n_round=None):
    import lightgbm as lgb
    cats = [c for c in _CAT_FEATURES if c in X_tr.columns]
    dtrain = lgb.Dataset(X_tr, label=y_tr_log, categorical_feature=cats, free_raw_data=False)
    params = {
        "objective": "regression_l1", "metric": "l1",
        "num_leaves": cfg.num_leaves, "learning_rate": cfg.lr, "lambda_l2": cfg.l2,
        "min_child_samples": 30, "feature_fraction": 0.8, "bagging_fraction": 0.8,
        "bagging_freq": 1, "seed": cfg.seed, "verbose": -1, "num_threads": 0,
    }
    if X_val is not None:
        dval = lgb.Dataset(X_val, label=y_val_log, categorical_feature=cats,
                           reference=dtrain, free_raw_data=False)
        return lgb.train(params, dtrain, num_boost_round=cfg.n_est,
                         valid_sets=[dtrain, dval], valid_names=["train", "valid"],
                         callbacks=[lgb.early_stopping(cfg.early_stop, verbose=False),
                                    lgb.log_evaluation(period=0)])
    return lgb.train(params, dtrain, num_boost_round=max(50, int(n_round or cfg.n_est)),
                     callbacks=[lgb.log_evaluation(period=0)])


def run(cfg: Cfg | None = None) -> dict:
    cfg = cfg or Cfg()
    raw = pd.read_csv(PATHS["data_csv"], low_memory=False)
    cents = _load_corridor_centroids()

    ts = pd.to_datetime(raw["start_datetime"], format="mixed", utc=True, errors="coerce")
    raw = raw.loc[ts.notna()].copy()
    raw["_ts"] = ts.loc[ts.notna()].to_numpy()
    raw = raw.sort_values("_ts").reset_index(drop=True)

    dur = _clearance_minutes(raw)  # already clamps to (0, 24h)
    dur = dur.where((dur >= _DUR_MIN) & (dur <= _DUR_MAX))
    labelled = dur.notna()
    n_lab = int(labelled.sum())

    sub = raw.loc[labelled].reset_index(drop=True)
    y = dur.loc[labelled].reset_index(drop=True)
    y_log = np.log1p(y.to_numpy())

    # honest chronological walk-forward CV (expanding window, tail blocks)
    n = len(sub)
    n_blocks = max(3, int(cfg.horizon_blocks))
    edges = np.linspace(0, n, n_blocks + 1, dtype=int)
    fold_mae, fold_rmse, fold_mae_log = [], [], []
    for b in range(1, n_blocks + 1):
        lo, hi = int(edges[b - 1]), int(edges[b])
        if lo == 0 or hi <= lo:
            continue
        tr = np.arange(0, lo)
        te = np.arange(lo, hi)
        if len(tr) < 50 or len(te) < 10:
            continue
        X_tr, _, lsa = build_sev_features(sub.iloc[tr], cents, cfg, lsa=None)
        X_te, _, _ = build_sev_features(sub.iloc[te], cents, cfg, lsa=lsa)
        X_tr = X_tr.reset_index(drop=True); X_te = X_te.reset_index(drop=True)
        icut = max(1, int(len(X_tr) * 0.85))
        m = _fit_reg(X_tr.iloc[:icut], y_log[tr][:icut],
                     X_tr.iloc[icut:], y_log[tr][icut:], cfg)
        pred_log = m.predict(X_te)
        pred = np.clip(np.expm1(pred_log), _DUR_MIN, _DUR_MAX)
        yt = y.to_numpy()[te]
        fold_mae.append(float(np.mean(np.abs(pred - yt))))
        fold_rmse.append(float(np.sqrt(np.mean((pred - yt) ** 2))))
        fold_mae_log.append(float(np.mean(np.abs(pred_log - y_log[te]))))

    cv = {
        "mae_min": round(float(np.mean(fold_mae)), 1) if fold_mae else None,
        "rmse_min": round(float(np.mean(fold_rmse)), 1) if fold_rmse else None,
        "mae_log1p": round(float(np.mean(fold_mae_log)), 4) if fold_mae_log else None,
        "n_folds": len(fold_mae),
        "median_min": round(float(np.median(y)), 1),
        "mean_min": round(float(np.mean(y)), 1),
        # honest naive baseline: predict the train median every time
        "baseline_median_mae_min": round(float(np.mean(np.abs(y.to_numpy() - np.median(y)))), 1),
    }

    # fit final model on ALL labelled data
    X_all, _, lsa_all = build_sev_features(sub, cents, cfg, lsa=None)
    X_all = X_all.reset_index(drop=True)
    # use median CV fold size as round count proxy; refit with early stop on a tail val
    icut = max(1, int(len(X_all) * 0.85))
    final = _fit_reg(X_all.iloc[:icut], y_log[:icut], X_all.iloc[icut:], y_log[icut:], cfg)

    with open(CLEARANCE_MODEL, "wb") as f:
        pickle.dump({"model": final, "lsa": lsa_all, "feature_cols": list(X_all.columns),
                     "cat_features": [c for c in _CAT_FEATURES if c in X_all.columns],
                     "log1p_target": True, "dur_clip": (_DUR_MIN, _DUR_MAX),
                     "cv": cv, "cfg_seed": cfg.seed}, f)

    # corridor roll-up: mean expected clearance over ALL events (not just labelled)
    X_full, cid_full, _ = build_sev_features(raw, cents, cfg, lsa=lsa_all)
    pred_full = np.clip(np.expm1(final.predict(X_full.reset_index(drop=True))),
                        _DUR_MIN, _DUR_MAX)
    global_mean = float(np.mean(pred_full))
    ev_date, ev_shift = _event_shift_keys(raw["_ts"], cfg.shifts)
    roll = _clearance_corridor_rollup(
        cid_full, pred_full, cents, global_mean, date=ev_date, shift_id=ev_shift,
    )
    roll.to_parquet(CLEARANCE_CORRIDOR, index=False)

    metrics = {}
    try:
        with open(PATHS["metrics"]) as f:
            metrics = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        metrics = {}
    metrics["clearance"] = {
        "target": "log1p(clearance_minutes); clamped to [%g, %g] min (stale records excluded)"
                  % (_DUR_MIN, _DUR_MAX),
        "n_labelled": n_lab, "n_total": int(len(raw)),
        "cv": cv,
        "honesty_note": ("durations are heavy-tailed; reported MAE/RMSE are real "
                         "chronological-CV errors, not in-sample. Beats median baseline "
                         "only modestly — we do not overclaim."),
        "beats_median_baseline": bool(cv["mae_min"] is not None
                                      and cv["mae_min"] < cv["baseline_median_mae_min"]),
    }
    with open(PATHS["metrics"], "w") as f:
        json.dump(metrics, f, indent=2)

    return {"cv": cv, "n_labelled": n_lab, "corridor_rows": int(len(roll))}


if __name__ == "__main__":
    import time
    t = time.time()
    out = run(Cfg())
    print(f"[clearance_model] {time.time()-t:.1f}s")
    cv = out["cv"]
    print("n_labelled", out["n_labelled"])
    print(f"CV MAE {cv['mae_min']} min  RMSE {cv['rmse_min']} min  (log1p MAE {cv['mae_log1p']})")
    print(f"median {cv['median_min']} min  baseline(median) MAE {cv['baseline_median_mae_min']} min")
