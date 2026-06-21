"""Schemas for POST /bandobast."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class BandobastReq(BaseModel):
    event_type: str = Field(..., min_length=1, description="e.g. rally, concert, VIP.")
    venue_corridor: int = Field(..., description="Venue corridor_id.")
    expected_crowd: int = Field(..., ge=100, description="Expected attendance.")
    date: str | None = None
    shift: ShiftId = ShiftId.S1
    p: int | None = Field(default=None, ge=1, le=200)


class ManpowerPlan(BaseModel):
    total_officers: int
    staging_on_venue: int
    perimeter: int
    traffic_control: int
    reserve: int


class DiversionSummary(BaseModel):
    primary: list[int]
    alt: list[int]
    preempt: list[int] = Field(default_factory=list)
    barricade: dict[str, Any] = Field(default_factory=dict)
    source: str = "precomputed"


class BandobastRes(BaseModel):
    event_type: str
    venue_corridor: int
    venue_name: str
    expected_crowd: int
    date: str
    shift: int
    officers_needed: int
    manpower: ManpowerPlan
    barricade: dict[str, Any] | None = None
    diversion: DiversionSummary
    staging_placement: dict[str, int]
    coverage_pct: float
    exp_resp_min: float | None = None
    spike_to: float
    medical_notes: str
    exit_notes: str
    order_text: str = ""
    proposal: bool = True
    basis: str = "LEARNED+PRESCRIBED"