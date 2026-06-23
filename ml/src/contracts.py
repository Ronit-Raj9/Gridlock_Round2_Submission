"""Artifact schemas shared across all agents. Producers MUST match these exactly.

forecast.parquet is THE central contract (LEARNED -> PRESCRIBED handoff).
corridors.csv ROW ORDER defines the index order of tt_matrix / coverage matrices.

``MANIFEST`` is the single source of truth for Layer B artifact validation at
write time (run_all) and load time (backend/data/artifacts.py).
"""
from __future__ import annotations

from typing import Any

# corridors.csv: centroids + two STATIC criticality columns (additive):
#   betweenness        = networkx betweenness_centrality over the k-NN (haversine)
#                        graph of the 21 corridor centroids (corridor as a network
#                        hub: high => removing it most disconnects the road graph).
#   dist_bottleneck_km = haversine km from the corridor centroid to the NEAREST
#                        known Bengaluru bottleneck (config.KNOWN_CHOKEPOINT_COORDS).
# Both are leakage-safe geography/topology (no temporal/target info).
CORRIDORS_COLS = ["corridor_id", "name", "lat", "lon", "zone", "police_station",
                  "betweenness", "dist_bottleneck_km"]

# Per-cell BILINGUAL (English+Kannada) free-text concept counts. Produced by
# data_prep from description+address using severity._TXT_KEYWORDS (one lexicon,
# shared), lagged by features.f_text so the FORECAST model ingests the same
# multilingual signal the severity/clearance models do.
TEXT_PANEL_COLS = [
    "n_txt_accident", "n_txt_closure", "n_txt_work", "n_txt_vip", "n_txt_water",
    "n_txt_tree", "n_txt_breakdown", "n_txt_event", "n_txt_slow", "n_kannada",
]

PANEL_COLS = [
    "corridor_id", "date", "shift_id", "n_incidents", "exposure",
    "n_road_closure", "n_priority_high", "breakdown_share", "dominant_cause",
] + TEXT_PANEL_COLS

# features.parquet = <feature columns...> + these:
FEATURES_META_COLS = ["corridor_id", "date", "shift_id"]
FEATURES_TARGET_COLS = ["y", "exposure"]

FORECAST_COLS = ["corridor_id", "date", "shift_id", "lambda_point", "lambda_upper"]

STAFFING_COLS = ["corridor_id", "shift_id", "a_offered", "c_required", "q"]

ALLOCATION_COLS = [
    "date", "shift_id", "p", "corridor_id", "units", "covered", "exp_resp_min",
    "severity_index",
]

# Per-corridor rollups, matching the shipped producers (severity.py::_corridor_rollup,
# clearance_model.py). Corridor-grained (no date/shift_id) — the OR layer + endpoints
# consume one row per corridor. (An earlier draft over-specified date/shift_id which
# the producers never emit, causing the strict loader to drop both artifacts.)
SEVERITY_CORRIDOR_COLS = [
    "corridor_id", "severity_index", "n_events", "share_elevated", "share_critical",
]

CLEARANCE_CORRIDOR_COLS = [
    "corridor_id", "exp_clearance_min", "n_events",
]

# allocation_summary.json
ALLOCATION_SUMMARY_KEYS = [
    "coverage_pct", "gini", "exp_resp_min", "vs_baselines",
]

# diversions.json : {str(corridor_id): {primary, alt, barricade, preempt}}
DIVERSION_ENTRY_KEYS = ["primary", "alt", "barricade", "preempt"]

# metrics.json walk_forward block (forecast scorecard; picp lives at top level as picp_0.90)
METRIC_KEYS = ["poisson_dev", "mae", "rmse", "precision_at_k", "pai", "pei"]

METRICS_WALK_FORWARD_KEYS = METRIC_KEYS

METRICS_TOP_KEYS = ["walk_forward", "best_objective", "n_corridors", "n_rows"]

# frames.pkl : dict[(date,shift_id,p)] -> {
#   "risk": {corridor_id: lambda_upper}, "placement": {corridor_id: units},
#   "coverage_pct": float, "exp_resp_min": float,
#   "diversions": {...}, "briefing": {"orders":[...], "summary_text": str} }


def check_cols(df, cols, name: str):
    """Raise if df missing any required column."""
    missing = [c for c in cols if c not in df.columns]
    if missing:
        raise ValueError(f"[contract] {name} missing cols: {missing}; has {list(df.columns)}")
    return True


def check_json_keys(obj: dict, keys: list[str], name: str) -> bool:
    """Raise if dict missing any required top-level key."""
    if not isinstance(obj, dict):
        raise ValueError(f"[contract] {name} must be a dict, got {type(obj).__name__}")
    missing = [k for k in keys if k not in obj]
    if missing:
        raise ValueError(f"[contract] {name} missing keys: {missing}; has {list(obj.keys())}")
    return True


def check_diversions(payload: dict, name: str = "diversions") -> bool:
    """Validate diversions.json corridor entries."""
    if not isinstance(payload, dict):
        raise ValueError(f"[contract] {name} must be a dict, got {type(payload).__name__}")
    for cid, entry in payload.items():
        if not isinstance(entry, dict):
            raise ValueError(f"[contract] {name}[{cid}] must be a dict")
        missing = [k for k in DIVERSION_ENTRY_KEYS if k not in entry]
        if missing:
            raise ValueError(
                f"[contract] {name}[{cid}] missing keys: {missing}; has {list(entry.keys())}",
            )
    return True


def check_metrics(payload: dict, name: str = "metrics") -> bool:
    """Validate metrics.json Layer B scorecard keys."""
    check_json_keys(payload, METRICS_TOP_KEYS, name)
    wf = payload.get("walk_forward")
    if not isinstance(wf, dict):
        raise ValueError(f"[contract] {name}.walk_forward must be a dict")
    missing = [k for k in METRICS_WALK_FORWARD_KEYS if k not in wf]
    if missing:
        raise ValueError(
            f"[contract] {name}.walk_forward missing keys: {missing}; has {list(wf.keys())}",
        )
    return True


def check_allocation_summary(payload: dict, name: str = "allocation_summary") -> bool:
    check_json_keys(payload, ALLOCATION_SUMMARY_KEYS, name)
    return True


# Layer B artifact registry: artifact name -> schema metadata.
# ``path_key`` maps to config.PATHS; ``kind`` is parquet | json.
MANIFEST: dict[str, dict[str, Any]] = {
    "forecast": {
        "path_key": "forecast",
        "kind": "parquet",
        "columns": FORECAST_COLS,
        "temporal_key": ["date", "shift_id"],
    },
    "staffing": {
        "path_key": "staffing",
        "kind": "parquet",
        "columns": STAFFING_COLS,
        "temporal_key": [],
    },
    "allocation": {
        "path_key": "allocation",
        "kind": "parquet",
        "columns": ALLOCATION_COLS,
        "temporal_key": ["date", "shift_id"],
    },
    "severity_corridor": {
        "path_key": "severity_corridor",
        "kind": "parquet",
        "columns": SEVERITY_CORRIDOR_COLS,
        "temporal_key": ["date", "shift_id"],
    },
    "clearance_corridor": {
        "path_key": "clearance_corridor",
        "kind": "parquet",
        "columns": CLEARANCE_CORRIDOR_COLS,
        "temporal_key": ["date", "shift_id"],
    },
    "allocation_summary": {
        "path_key": "allocation_summary",
        "kind": "json",
        "columns": ALLOCATION_SUMMARY_KEYS,
        "temporal_key": [],
        "validator": "allocation_summary",
    },
    "diversions": {
        "path_key": "diversions",
        "kind": "json",
        "columns": DIVERSION_ENTRY_KEYS,
        "temporal_key": [],
        "validator": "diversions",
    },
    "metrics": {
        "path_key": "metrics",
        "kind": "json",
        "columns": METRICS_TOP_KEYS,
        "temporal_key": [],
        "validator": "metrics",
    },
}


def validate_artifact(name: str, obj: Any) -> bool:
    """Validate a loaded or freshly-built artifact against ``MANIFEST``."""
    spec = MANIFEST.get(name)
    if spec is None:
        raise KeyError(f"unknown artifact: {name}")
    kind = spec["kind"]
    if kind == "parquet":
        return check_cols(obj, spec["columns"], name)
    validator = spec.get("validator", "json_keys")
    if validator == "diversions":
        return check_diversions(obj, name)
    if validator == "metrics":
        return check_metrics(obj, name)
    if validator == "allocation_summary":
        return check_allocation_summary(obj, name)
    return check_json_keys(obj, spec["columns"], name)
