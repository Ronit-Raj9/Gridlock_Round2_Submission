"""Schemas for GET /surge — aligned with frontend types/api.ts."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class SurgeSignal(BaseModel):
    source: str
    value: float
    baseline: float
    delta_pct: float
    unit: str | None = None


class SurgeWarning(BaseModel):
    id: str
    event_name: str
    venue_corridor: int
    venue_name: str
    event_date: str
    expected_crowd: int
    risk_score: float
    tier: Literal["watch", "warning", "critical"]
    signals: list[SurgeSignal]
    recommendation: str


class SurgeRes(BaseModel):
    warnings: list[SurgeWarning]
    date: str
    shift: int
    mode: str = "event-metadata"
    proposal: bool = True