"""Forecast response schemas.

LEARNED demand. ``lambda_point`` = point estimate, ``lambda_upper`` = robust
(conformal) upper bound used by the optimizer. ``conf`` = nominal interval
coverage (from metrics PICP when available, else the conformal alpha target).
"""
from __future__ import annotations

from pydantic import BaseModel


class ForecastRow(BaseModel):
    corridor_id: int
    lambda_point: float
    lambda_upper: float
    conf: float | None = None
    basis: str = "LEARNED"
