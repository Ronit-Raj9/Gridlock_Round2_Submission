"""Artifact schemas shared across all agents. Producers MUST match these exactly.

forecast.parquet is THE central contract (LEARNED -> PRESCRIBED handoff).
corridors.csv ROW ORDER defines the index order of tt_matrix / coverage matrices.
"""
from __future__ import annotations

CORRIDORS_COLS = ["corridor_id", "name", "lat", "lon", "zone", "police_station"]

PANEL_COLS = [
    "corridor_id", "date", "shift_id", "n_incidents", "exposure",
    "n_road_closure", "n_priority_high", "breakdown_share", "dominant_cause",
]

# features.parquet = <feature columns...> + these:
FEATURES_META_COLS = ["corridor_id", "date", "shift_id"]
FEATURES_TARGET_COLS = ["y", "exposure"]

FORECAST_COLS = ["corridor_id", "date", "shift_id", "lambda_point", "lambda_upper"]

STAFFING_COLS = ["corridor_id", "shift_id", "a_offered", "c_required", "q"]

ALLOCATION_COLS = ["date", "shift_id", "p", "corridor_id", "units", "covered", "exp_resp_min"]
# allocation_summary.json : {coverage_pct, gini, exp_resp_min, vs_baselines:{name:coverage_pct}}

# diversions.json : {str(corridor_id): {primary:[ids], alt:[ids], barricade:{...}, preempt:[ids]}}

# frames.pkl : dict[(date,shift_id,p)] -> {
#   "risk": {corridor_id: lambda_upper}, "placement": {corridor_id: units},
#   "coverage_pct": float, "exp_resp_min": float,
#   "diversions": {...}, "briefing": {"orders":[...], "summary_text": str} }

# metric_fn(y_true, y_pred, meta=None, k=5) -> dict with at least:
METRIC_KEYS = ["poisson_dev", "mae", "rmse", "precision_at_k", "pai", "pei", "picp"]


def check_cols(df, cols, name: str):
    """Raise if df missing any required column."""
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"[contract] {name} missing cols: {missing}; has {list(df.columns)}")
    return True
