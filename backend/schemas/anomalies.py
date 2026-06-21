"""Schemas for GET /anomalies."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class AnomalyItem(BaseModel):
    corridor_id: int
    corridor_name: str | None = None
    lambda_upper: float
    median: float
    ratio: float
    severity: Literal["watch", "warning", "critical"]


class AnomaliesRes(BaseModel):
    anomalies: list[AnomalyItem]
    date: str
    shift: int
    median_lambda_upper: float