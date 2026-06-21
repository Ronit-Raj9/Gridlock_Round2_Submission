"""F8 — Hawkes-inspired cascade risk flags.

After high ``lambda_upper`` corridors in the current shift, neighbours within the
``tt_matrix`` coverage radius (``tau_min``) receive boosted cascade risk scores
for the *next* shift (spatial contagion heuristic — not a fitted Hawkes process).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from src.travel_time import coverage_matrix


def _corridor_index(cid: int, n: int) -> int | None:
    """Map corridor_id to matrix row/col index (0..n-1)."""
    i = int(cid)
    return i if 0 <= i < n else None


def cascade_flags(
    forecast_df: pd.DataFrame,
    tt_matrix: np.ndarray,
    tau_min: float,
    *,
    trigger_quantile: float = 0.75,
    min_risk: float = 0.35,
) -> list[dict]:
    """Flag corridors at cascade risk from high-intensity neighbours.

    Parameters
    ----------
    forecast_df : rows for one (date, shift) with ``corridor_id``, ``lambda_upper``.
    tt_matrix   : NxN travel-time minutes (symmetric).
    tau_min     : coverage radius in minutes.

    Returns
    -------
    list of ``{corridor_id, cascade_risk, trigger_corridor}`` sorted by risk desc.
    """
    if forecast_df is None or forecast_df.empty or tt_matrix is None:
        return []

    tt = np.asarray(tt_matrix, dtype=float)
    n = tt.shape[0]
    if n == 0:
        return []

    sub = forecast_df.copy()
    if "lambda_upper" not in sub.columns:
        return []

    upper = sub["lambda_upper"].astype(float).to_numpy()
    if not np.isfinite(upper).any() or float(np.nanmax(upper)) <= 0:
        return []

    threshold = float(np.nanquantile(upper, trigger_quantile))
    triggers = sub[sub["lambda_upper"].astype(float) >= threshold]
    if triggers.empty:
        triggers = sub.nlargest(max(1, min(3, len(sub))), "lambda_upper")

    cov = coverage_matrix(tt, tau_min)
    max_upper = float(np.nanmax(upper)) or 1.0
    tau = max(float(tau_min), 1.0)

    risks: dict[int, tuple[float, int]] = {}
    for row in triggers.itertuples(index=False):
        trig_cid = _corridor_index(getattr(row, "corridor_id"), n)
        if trig_cid is None:
            continue
        trig_intensity = float(getattr(row, "lambda_upper")) / max_upper
        for j in range(n):
            if j == trig_cid or cov[trig_cid, j] == 0:
                continue
            tt_ij = float(tt[trig_cid, j])
            decay = math.exp(-tt_ij / tau)
            risk = min(1.0, trig_intensity * decay * 0.9 + 0.1)
            prev = risks.get(j)
            if prev is None or risk > prev[0]:
                risks[j] = (risk, trig_cid)

    out = [
        {
            "corridor_id": int(cid),
            "cascade_risk": round(float(risk), 3),
            "trigger_corridor": int(trig),
        }
        for cid, (risk, trig) in risks.items()
        if risk >= min_risk
    ]
    out.sort(key=lambda x: x["cascade_risk"], reverse=True)
    return out