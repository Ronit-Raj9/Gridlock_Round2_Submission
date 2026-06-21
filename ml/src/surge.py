"""F28 — Contest-safe crowd-surge early-warning.

Fuses forecast spikes on demo replay dates with inject-event presets (RCB match,
rain waterlogging, festival procession). No live external feeds.
"""
from __future__ import annotations

import pandas as pd

# Mirrors frontend ``config/presets.ts`` inject scenarios.
INJECT_PRESETS: list[dict] = [
    {
        "id": "rcb-match",
        "label": "RCB match-end surge",
        "corridor_id": 4,
        "magnitude": 3.0,
        "time": "19:00",
        "description": "Chinnaswamy Stadium crowd dispersal ×3",
    },
    {
        "id": "rain-flood",
        "label": "Heavy rain waterlogging",
        "corridor_id": 10,
        "magnitude": 2.0,
        "time": "17:30",
        "description": "Mysore Road monsoon backlog",
    },
    {
        "id": "festival",
        "label": "Festival procession",
        "corridor_id": 5,
        "magnitude": 2.5,
        "time": "20:00",
        "description": "CBD procession spillover",
    },
]


def _median_by_corridor(forecast_df: pd.DataFrame) -> pd.Series:
    if forecast_df is None or forecast_df.empty:
        return pd.Series(dtype=float)
    return (
        forecast_df.groupby("corridor_id", observed=True)["lambda_upper"]
        .median()
        .astype(float)
    )


def surge_warnings(
    forecast_df: pd.DataFrame,
    demo_dates: list[str] | None,
    *,
    spike_ratio: float = 1.8,
    min_score: float = 0.45,
) -> list[dict]:
    """Score surge risk per (date, corridor) on demo dates.

    Returns
    -------
    list of ``{date, corridor_id, score, signals[]}`` sorted by score desc.
    """
    if forecast_df is None or forecast_df.empty:
        return []

    fc = forecast_df.copy()
    fc["date"] = pd.to_datetime(fc["date"]).dt.strftime("%Y-%m-%d")
    dates = [str(d) for d in (demo_dates or [])]
    if not dates:
        dates = sorted(fc["date"].unique())[-6:]

    med = _median_by_corridor(fc)
    if med.empty:
        return []

    preset_by_cid = {int(p["corridor_id"]): p for p in INJECT_PRESETS}
    warnings: list[dict] = []

    for date in dates:
        day = fc[fc["date"] == str(date)]
        if day.empty:
            continue
        day_max = (
            day.groupby("corridor_id", observed=True)["lambda_upper"]
            .max()
            .astype(float)
        )
        for cid, upper in day_max.items():
            cid = int(cid)
            baseline = float(med.get(cid, med.median() if len(med) else 1.0))
            if baseline <= 0:
                baseline = 1.0
            ratio = float(upper) / baseline
            signals: list[str] = []

            if ratio >= spike_ratio:
                signals.append(f"forecast_spike:{ratio:.2f}x_median")
            preset = preset_by_cid.get(cid)
            if preset is not None:
                signals.append(f"inject_preset:{preset['id']}")
                ratio = max(ratio, float(preset["magnitude"]))

            if not signals:
                continue

            score = min(1.0, 0.25 + 0.25 * min(ratio, 4.0) / 4.0 + 0.15 * len(signals))
            if preset is not None and ratio >= float(preset["magnitude"]) * 0.85:
                score = min(1.0, score + 0.12)

            if score < min_score:
                continue

            warnings.append({
                "date": str(date),
                "corridor_id": cid,
                "score": round(float(score), 3),
                "signals": signals,
            })

    warnings.sort(key=lambda x: (x["score"], x["date"]), reverse=True)
    return warnings