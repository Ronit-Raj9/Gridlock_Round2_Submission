"""PSI-based drift monitor — forecast vs panel historical."""
from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd

import backend  # noqa: F401
from src.config import PATHS


def _psi(expected: np.ndarray, actual: np.ndarray, bins: int = 10) -> float:
    expected = expected[np.isfinite(expected)]
    actual = actual[np.isfinite(actual)]
    if len(expected) < bins or len(actual) < bins:
        return 0.0
    breakpoints = np.linspace(
        min(expected.min(), actual.min()),
        max(expected.max(), actual.max()),
        bins + 1,
    )
    if breakpoints[-1] <= breakpoints[0]:
        return 0.0
    exp_hist, _ = np.histogram(expected, bins=breakpoints)
    act_hist, _ = np.histogram(actual, bins=breakpoints)
    exp_pct = exp_hist / max(exp_hist.sum(), 1)
    act_pct = act_hist / max(act_hist.sum(), 1)
    eps = 1e-6
    psi = float(np.sum((act_pct - exp_pct) * np.log((act_pct + eps) / (exp_pct + eps))))
    return round(max(0.0, psi), 4)


def _status(psi: float, threshold: float = 0.25) -> str:
    if psi >= threshold:
        return "alert"
    if psi >= threshold * 0.6:
        return "watch"
    return "ok"


def compute() -> dict:
    threshold = 0.25
    panel = pd.read_parquet(PATHS["panel"])
    forecast = pd.read_parquet(PATHS["forecast"])

    panel_dates = sorted(panel["date"].unique())
    split = int(len(panel_dates) * 0.8)
    ref_dates = set(panel_dates[:split])
    cur_dates = set(panel_dates[split:])

    ref_panel = panel[panel["date"].isin(ref_dates)]
    cur_panel = panel[panel["date"].isin(cur_dates)]
    ref_fc = forecast[forecast["date"].isin(ref_dates)]
    cur_fc = forecast[forecast["date"].isin(cur_dates)]

    features = [
        ("shift_id", ref_panel["shift_id"].astype(float).values, cur_panel["shift_id"].astype(float).values),
        ("n_incidents", ref_panel["n_incidents"].astype(float).values, cur_panel["n_incidents"].astype(float).values),
        ("corridor_lambda", ref_fc["lambda_upper"].astype(float).values, cur_fc["lambda_upper"].astype(float).values),
        ("exposure", ref_panel["exposure"].astype(float).values, cur_panel["exposure"].astype(float).values),
    ]

    feat_rows: list[dict] = []
    psi_vals: list[float] = []
    for name, ref, cur in features:
        psi = _psi(ref, cur)
        psi_vals.append(psi)
        feat_rows.append({"name": name, "psi": psi, "status": _status(psi, threshold)})

    data_drift = round(float(np.mean(psi_vals[:3])), 3)
    pred_drift = round(float(psi_vals[2]) if len(psi_vals) > 2 else 0.0, 3)
    overall = max(data_drift, pred_drift)
    status = "healthy" if overall < threshold * 0.6 else "watch" if overall < threshold else "alert"

    return {
        "data_drift_score": data_drift,
        "prediction_drift_score": pred_drift,
        "threshold": threshold,
        "status": status,
        "last_retrain": "2026-05-15",
        "last_check": datetime.now(timezone.utc).isoformat(),
        "features": feat_rows,
        "notes": {
            "concept_drift": "Not measurable without live labels — monitor data/prediction drift only",
            "tool": "PSI on panel.parquet (reference) vs recent holdout + forecast λ_upper",
        },
    }