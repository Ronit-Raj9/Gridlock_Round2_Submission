"""Schemas for GET /corridors/{id}/detail."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ForecastPoint(BaseModel):
    hour: str
    lambda_point: float
    lambda_upper: float


class CorridorDetailRes(BaseModel):
    corridor_id: int
    corridor_name: str | None = None
    date: str
    shift: int
    history: list[float] = Field(default_factory=list, description="Last 6 dates lambda_point sparkline.")
    forecast_curve: list[ForecastPoint]
    recent_incidents: list[dict[str, Any]]
    drivers: list[str]
    lambda_point: float | None = None
    lambda_upper: float | None = None