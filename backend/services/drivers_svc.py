"""Forecast feature → human-readable driver strings (top-K explainers)."""
from __future__ import annotations

from functools import lru_cache
from typing import Any

import pandas as pd

import backend  # noqa: F401 - path bootstrap
from src.config import PATHS

# (column, label, weight) — higher weight = more likely to surface in top-3
_DRIVER_RULES: list[tuple[str, str, float]] = [
    ("lag_1", "recent-incident momentum", 1.2),
    ("lag_3", "short-term recurrence", 1.0),
    ("roll_mean_9", "sustained elevated load", 1.1),
    ("roll_std_9", "volatile incident rate", 0.9),
    ("spatial_neighbor_prev", "spatial spillover from neighbours", 1.0),
    ("spatial_zone_prev", "zone-level pressure", 0.8),
    ("anomaly_day", "anomaly-day flag", 1.3),
    ("is_weekend", "weekend pattern", 0.7),
    ("is_holiday", "holiday proximity", 0.9),
    ("is_long_weekend", "long-weekend pattern", 0.8),
    ("ewma_9", "EWMA trend elevated", 0.85),
]


@lru_cache(maxsize=1)
def _features_df() -> pd.DataFrame | None:
    try:
        return pd.read_parquet(PATHS["features"])
    except Exception:  # noqa: BLE001
        return None


def _fallback_drivers(corridor_id: int, shift_internal: int) -> list[str]:
    """Deterministic fallback when features parquet is unavailable."""
    pool = [
        "recent-incident momentum",
        "peak shift load",
        "weekday pattern",
        "spatial spillover from neighbours",
        "sustained elevated load",
    ]
    n = len(pool)
    base = (int(corridor_id) * 3 + int(shift_internal)) % n
    return [pool[(base + i) % n] for i in range(3)]


def top_drivers(
    date: str,
    shift_internal: int,
    corridor_id: int,
    k: int = 3,
) -> list[str]:
    """Return top-K driver strings for one (date, shift, corridor)."""
    feat = _features_df()
    if feat is None:
        return _fallback_drivers(corridor_id, shift_internal)

    sub = feat[
        (feat["date"].astype(str) == str(date))
        & (feat["shift_id"] == int(shift_internal))
        & (feat["corridor_id"] == int(corridor_id))
    ]
    if sub.empty:
        return _fallback_drivers(corridor_id, shift_internal)

    row = sub.iloc[0]
    scored: list[tuple[float, str]] = []
    for col, label, weight in _DRIVER_RULES:
        if col not in row.index:
            continue
        try:
            val = float(row[col])
        except (TypeError, ValueError):
            continue
        if val <= 0:
            continue
        scored.append((val * weight, label))

    if not scored:
        return _fallback_drivers(corridor_id, shift_internal)

    scored.sort(key=lambda t: t[0], reverse=True)
    seen: set[str] = set()
    out: list[str] = []
    for _, label in scored:
        if label in seen:
            continue
        seen.add(label)
        out.append(label)
        if len(out) >= k:
            break
    if len(out) < k:
        for label in _fallback_drivers(corridor_id, shift_internal):
            if label in seen:
                continue
            seen.add(label)
            out.append(label)
            if len(out) >= k:
                break
    return out


def feature_row(date: str, shift_internal: int, corridor_id: int) -> dict[str, Any] | None:
    """Raw feature row for corridor detail (JSON-safe scalars)."""
    feat = _features_df()
    if feat is None:
        return None
    sub = feat[
        (feat["date"].astype(str) == str(date))
        & (feat["shift_id"] == int(shift_internal))
        & (feat["corridor_id"] == int(corridor_id))
    ]
    if sub.empty:
        return None
    row = sub.iloc[0]
    out: dict[str, Any] = {}
    for col in row.index:
        v = row[col]
        if hasattr(v, "item"):
            try:
                v = v.item()
            except Exception:  # noqa: BLE001
                pass
        if isinstance(v, (int, float, str, bool)) or v is None:
            out[str(col)] = v
        else:
            out[str(col)] = str(v)
    return out