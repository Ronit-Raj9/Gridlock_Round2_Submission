"""Schema for GET /model-card/calibration — reliability diagram inputs.

From ``metrics.json::calibration`` (isotonic). bin_table is the 10-bin reliability
table; slopes/MAE show the calibration fix (1.377 -> 0.994, 0.181 -> 0.020).
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class CalibrationRes(BaseModel):
    method: str | None = None
    bin_table: list[dict[str, Any]] = []
    bin_mae_before: float | None = None
    bin_mae_after: float | None = None
    slope_before: float | None = None
    slope_after: float | None = None
