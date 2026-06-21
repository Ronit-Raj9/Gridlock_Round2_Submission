"""Schemas for POST /close-corridor."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class CloseCorridorReq(BaseModel):
    date: str | None = None
    shift: ShiftId = ShiftId.S1
    corridor: int = Field(..., description="Corridor_id to close.")
    p: int | None = Field(default=None, ge=1, le=200)
    robust: bool = True


class CloseCorridorRes(BaseModel):
    placement: dict[str, int]
    coverage_pct: float
    exp_resp_min: float | None
    baseline_coverage_pct: float
    baseline_exp_resp_min: float | None
    delta_coverage: float
    delta_resp: float | None
    diversion: dict[str, Any] | None = None
    closed_corridor: int
    date: str
    shift: int
    proposal: bool = True