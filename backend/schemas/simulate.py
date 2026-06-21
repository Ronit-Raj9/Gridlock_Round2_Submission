"""Schemas for POST /simulate (what-if scoring vs baselines)."""
from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class SimReq(BaseModel):
    date: str | None = None
    shift: ShiftId = ShiftId.S1
    placement: dict[str, int] = Field(
        ..., description="corridor_id -> units to score (keys may be int-like strings)."
    )
    p: int | None = Field(default=None, ge=1, le=200)
    tau: float | None = Field(default=None, gt=0, le=60)
    robust: bool = True


class BaselineKpis(BaseModel):
    coverage: float
    exp_resp: float | None


class SimRes(BaseModel):
    coverage: float
    exp_resp: float | None
    vs_baselines: dict[str, BaselineKpis]
    date: str
    shift: int
    proposal: bool = True
