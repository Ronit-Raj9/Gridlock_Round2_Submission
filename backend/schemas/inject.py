"""Schemas for POST /inject-event (planned event -> re-solved frame)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class InjectReq(BaseModel):
    date: str | None = None
    shift: ShiftId = ShiftId.S1
    corridor: int = Field(..., description="Corridor_id receiving the planned-event spike.")
    magnitude: float | None = Field(
        default=None, gt=0, description="Spike-to demand level. None -> auto (dominate)."
    )
    p: int | None = Field(default=None, ge=1, le=200)
    robust: bool = True


class InjectRes(BaseModel):
    risk: dict[str, float]
    placement: dict[str, int]
    coverage_pct: float
    exp_resp_min: float | None
    diversions: dict[str, Any] | None = None
    injected_corridor: int
    spike_to: float
    date: str
    shift: int
    proposal: bool = True
