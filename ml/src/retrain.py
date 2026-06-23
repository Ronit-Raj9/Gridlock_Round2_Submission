"""F38 — Nightly retrain / drift check stub.

Loads features, runs a subsampled walk-forward score, compares to ``metrics.json``,
and returns a drift report. By default does **not** refit or overwrite production
artifacts (contest-safe).

When ``PRAHARI_REFRESH_ARTIFACTS=1`` (or ``refresh=True``) and drift exceeds the
retrain threshold, calls ``run_all.refresh_pipeline`` + ``artifacts.reload_all``
so a scheduler can keep Layer B data current without restarting the backend.
"""
from __future__ import annotations

import json
import os
from dataclasses import replace

import numpy as np
import pandas as pd

from src.config import PATHS, Cfg
from src.data_prep import build_panel
from src.features import build_features
from src.experiment import walk_forward


_DRIFT_THRESHOLD = 0.15
_RETRAIN_THRESHOLD = 0.22


def _refresh_enabled(explicit: bool | None) -> bool:
    if explicit is not None:
        return explicit
    return os.environ.get("PRAHARI_REFRESH_ARTIFACTS", "").lower() in ("1", "true", "yes")


def _load_baseline_metrics() -> dict:
    path = PATHS["metrics"]
    if not os.path.isfile(path):
        return {}
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _psi_proxy(recent: pd.Series, reference: pd.Series, bins: int = 10) -> float:
    """Lightweight PSI between two 1-D distributions (Evidently-compatible stub)."""
    recent = recent.replace([np.inf, -np.inf], np.nan).dropna()
    reference = reference.replace([np.inf, -np.inf], np.nan).dropna()
    if recent.empty or reference.empty:
        return 0.0
    edges = np.quantile(reference.to_numpy(), np.linspace(0, 1, bins + 1))
    edges = np.unique(edges)
    if len(edges) < 3:
        return 0.0
    eps = 1e-6
    r_hist, _ = np.histogram(recent, bins=edges)
    b_hist, _ = np.histogram(reference, bins=edges)
    r_pct = r_hist / max(r_hist.sum(), 1) + eps
    b_pct = b_hist / max(b_hist.sum(), 1) + eps
    psi = float(np.sum((r_pct - b_pct) * np.log(r_pct / b_pct)))
    return max(0.0, psi)


def _feature_drift_score(X: pd.DataFrame, meta: pd.DataFrame) -> float:
    """PSI on a numeric feature column (``lambda_lag_1`` proxy or first numeric)."""
    if X is None or X.empty or meta is None or meta.empty:
        return 0.0
    dates = pd.to_datetime(meta["date"])
    cutoff = dates.quantile(0.8)
    recent_mask = dates >= cutoff
    col = None
    for cand in ("lambda_lag_1", "roll_mean_3", "hour_sin"):
        if cand in X.columns:
            col = cand
            break
    if col is None:
        num_cols = X.select_dtypes(include=[np.number]).columns
        col = num_cols[0] if len(num_cols) else None
    if col is None:
        return 0.0
    return _psi_proxy(X.loc[recent_mask, col], X.loc[~recent_mask, col])


def _maybe_refresh_artifacts(
    cfg: Cfg,
    *,
    refresh: bool | None,
    ctx=None,
    settings=None,
) -> dict | None:
    """Run refresh_pipeline + reload_all when enabled; no-op otherwise."""
    if not _refresh_enabled(refresh):
        return None
    try:
        from ml.run_all import refresh_pipeline

        refresh_pipeline(cfg)
        if ctx is not None and settings is not None:
            from backend.data.artifacts import reload_all

            return reload_all(ctx, settings)
        return {"status": "refreshed", "reload": "skipped (no ctx)"}
    except Exception as exc:  # noqa: BLE001
        return {"status": "failed", "error": str(exc)}


def retrain_check(
    cfg: Cfg | None = None,
    *,
    refresh: bool | None = None,
    ctx=None,
    settings=None,
) -> dict:
    """Compare fresh walk-forward metrics to stored ``metrics.json``.

    Returns
    -------
    dict with ``drift_score``, ``should_retrain``, ``metrics_delta``, plus diagnostics.
    When ``should_retrain`` and refresh is enabled, includes ``artifact_refresh``.
    """
    cfg = cfg or Cfg()
    baseline = _load_baseline_metrics()
    stored = (baseline.get("walk_forward") or {}) if baseline else {}

    metrics_delta: dict[str, float] = {}
    current: dict[str, float] = {}
    data_drift = 0.0
    status = "skipped"

    try:
        if not os.path.isfile(PATHS["features"]):
            panel = build_panel(cfg)
            X, y, exposure, meta = build_features(panel, cfg, persist=False)
        else:
            panel = build_panel(cfg)
            X, y, exposure, meta = build_features(panel, cfg)

        data_drift = _feature_drift_score(X, meta)

        fast_cfg = replace(
            cfg,
            dev_subsample=45,
            n_est=400,
            early_stop=50,
            horizon_blocks=4,
        )
        wf = walk_forward(X, y, exposure, meta, fast_cfg)
        current = {
            "poisson_dev": float(wf.get("poisson_dev", np.nan)),
            "precision_at_k": float(wf.get("precision_at_k", np.nan)),
            "mae": float(wf.get("mae", np.nan)),
        }
        status = "evaluated"
    except Exception as exc:  # noqa: BLE001 - honest stub fallback
        current = {
            "poisson_dev": float(stored.get("poisson_dev", np.nan)),
            "precision_at_k": float(stored.get("precision_at_k", np.nan)),
            "mae": float(stored.get("mae", np.nan)),
        }
        status = f"fallback ({exc})"

    for key in ("poisson_dev", "precision_at_k", "mae"):
        old = stored.get(key)
        new = current.get(key)
        if old is None or new is None or not np.isfinite(new):
            continue
        metrics_delta[key] = round(float(new - old), 4)

    rel_dev = 0.0
    if stored.get("poisson_dev") and np.isfinite(current.get("poisson_dev", np.nan)):
        rel_dev = abs(current["poisson_dev"] - stored["poisson_dev"]) / max(
            float(stored["poisson_dev"]), 1e-6,
        )

    rel_prec = 0.0
    if stored.get("precision_at_k") and np.isfinite(current.get("precision_at_k", np.nan)):
        rel_prec = abs(current["precision_at_k"] - stored["precision_at_k"]) / max(
            float(stored["precision_at_k"]), 1e-3,
        )

    drift_score = round(
        float(max(rel_dev, rel_prec * 0.8, min(data_drift, 1.0) * 0.5)),
        4,
    )
    should_retrain = bool(
        drift_score >= _RETRAIN_THRESHOLD
        or (rel_dev >= _DRIFT_THRESHOLD and current.get("poisson_dev", 0) > stored.get("poisson_dev", 0))
    )

    out = {
        "drift_score": drift_score,
        "should_retrain": should_retrain,
        "metrics_delta": metrics_delta,
        "data_drift_score": round(float(data_drift), 4),
        "prediction_drift_score": drift_score,
        "current_metrics": current,
        "baseline_metrics": stored,
        "status": status,
        "threshold": _RETRAIN_THRESHOLD,
    }

    if should_retrain:
        refresh_result = _maybe_refresh_artifacts(cfg, refresh=refresh, ctx=ctx, settings=settings)
        if refresh_result is not None:
            out["artifact_refresh"] = refresh_result

    return out
