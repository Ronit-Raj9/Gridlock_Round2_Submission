"""Schemas for GET /shift-plan."""
from __future__ import annotations

from pydantic import BaseModel, Field


class ShiftPlanRow(BaseModel):
    corridor_id: int
    corridor_name: str
    current_units: int = Field(..., description="Units currently staged (prev shift).")
    planned_units: int = Field(..., description="Recommended units this shift.")
    planned: int | None = Field(default=None, description="Alias for planned_units.")
    current: int | None = Field(default=None, description="Alias for current_units.")
    delta: int = Field(..., description="planned - current")
    attendance_gap: bool = Field(..., description="True when roster attendance short.")
    attendance_pct: float | None = Field(default=None, ge=0, le=100)


class ShiftPlanShift(BaseModel):
    shift: int
    label: str
    hours: str
    rows: list[ShiftPlanRow]
    placement: dict[str, int]
    coverage_pct: float
    exp_resp_min: float | None = None
    relocations: int
    max_relocations: int = 3
    attendance_gaps: int
    approved: bool = False
    published: bool = False


class ShiftPlanRes(BaseModel):
    date: str
    shifts: list[ShiftPlanShift]
    proposal: bool = True