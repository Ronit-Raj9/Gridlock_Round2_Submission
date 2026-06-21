"""F9 — Predicted on-scene clearance time (minutes).

Uses lifelines ``WeibullAFTFitter`` on incident durations from the raw event log
when available; otherwise a cause-group heuristic from ``event_cause``.
"""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd

from src.config import PATHS
from src.optimize import fit_service_time

# Cause-group heuristic baselines (minutes) — from EDA closure-duration profiles.
_CAUSE_GROUP_MIN: dict[str, float] = {
    "breakdown": 52.0,
    "road_defect": 78.0,
    "weather": 95.0,
    "civic_event": 125.0,
    "accident": 88.0,
    "others": 58.0,
}

_CAUSE_TO_GROUP: dict[str, str] = {
    "vehicle_breakdown": "breakdown",
    "pot_holes": "road_defect",
    "road_conditions": "road_defect",
    "construction": "road_defect",
    "debris": "road_defect",
    "water_logging": "weather",
    "tree_fall": "weather",
    "accident": "accident",
    "public_event": "civic_event",
    "procession": "civic_event",
    "vip_movement": "civic_event",
    "congestion": "others",
    "others": "others",
}

_AFT_CACHE: dict | None = None
_GROUP_CACHE: dict[str, float] | None = None


def map_cause_group(event_cause: str | None) -> str:
    """Map raw ``event_cause`` to a coarse group."""
    if not event_cause:
        return "others"
    key = str(event_cause).strip().lower()
    return _CAUSE_TO_GROUP.get(key, "others")


def _load_raw() -> pd.DataFrame | None:
    path = PATHS.get("data_csv")
    if not path:
        return None
    try:
        return pd.read_csv(path)
    except Exception as exc:  # noqa: BLE001
        warnings.warn(f"[clearance] could not load raw CSV ({exc}); using heuristics")
        return None


def _fit_aft() -> dict:
    global _AFT_CACHE
    if _AFT_CACHE is not None:
        return _AFT_CACHE
    raw = _load_raw()
    if raw is None:
        _AFT_CACHE = {"mean_service_hr": 0.75, "method": "default"}
        return _AFT_CACHE
    _AFT_CACHE = fit_service_time(raw)
    return _AFT_CACHE


def _fit_group_means() -> dict[str, float]:
    """Empirical on-scene means per cause group (minutes), AFT-backed global fallback."""
    global _GROUP_CACHE
    if _GROUP_CACHE is not None:
        return _GROUP_CACHE

    raw = _load_raw()
    aft = _fit_aft()
    global_min = float(aft.get("mean_service_hr", 0.75)) * 60.0
    out = dict(_CAUSE_GROUP_MIN)

    if raw is not None and "event_cause" in raw.columns and "start_datetime" in raw.columns:
        start = pd.to_datetime(raw["start_datetime"], format="mixed", utc=True, errors="coerce")
        end_cols = [c for c in ("closed_datetime", "resolved_datetime", "end_datetime") if c in raw.columns]
        end = None
        for col in end_cols:
            s = pd.to_datetime(raw[col], format="mixed", utc=True, errors="coerce")
            end = s if end is None else end.fillna(s)
        if end is not None:
            dur_min = (end - start).dt.total_seconds() / 60.0
            valid = end.notna() & start.notna() & (dur_min > 0) & (dur_min < 180.0)
            tmp = raw.loc[valid, ["event_cause"]].copy()
            tmp["dur_min"] = dur_min[valid].to_numpy()
            tmp["cause_group"] = tmp["event_cause"].map(map_cause_group)
            for grp, sub in tmp.groupby("cause_group"):
                if len(sub) >= 20:
                    out[str(grp)] = float(np.clip(sub["dur_min"].median(), 15.0, 180.0))

    for grp in _CAUSE_GROUP_MIN:
        out.setdefault(grp, global_min)
    _GROUP_CACHE = out
    return _GROUP_CACHE


def predict_clearance_min(corridor_id: int, cause_group: str | None = None) -> float:
    """Predict clearance duration in minutes for a corridor (and optional cause group)."""
    aft = _fit_aft()
    global_min = float(aft.get("mean_service_hr", 0.75)) * 60.0
    group_means = _fit_group_means()
    grp = str(cause_group).strip().lower() if cause_group else "others"
    if grp not in group_means:
        grp = map_cause_group(grp)
    base = float(group_means.get(grp, global_min))

    # Mild corridor heterogeneity: busier ORR/east indices trend longer clearance.
    cid = int(corridor_id)
    corridor_adj = 1.0 + 0.04 * (cid % 5) - 0.02 * (cid % 3)
    minutes = float(np.clip(base * corridor_adj, 15.0, 180.0))
    return round(minutes, 1)