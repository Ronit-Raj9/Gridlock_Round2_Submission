"""Schemas for POST /optimize (placement proposal)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class OptimizeReq(BaseModel):
    date: str | None = Field(
        default=None, description="Forecast date key (YYYY-MM-DD). None -> first available."
    )
    shift: ShiftId = ShiftId.S1
    p: int = Field(default=8, ge=1, le=200, description="Response-unit budget.")
    tau: float = Field(default=12.0, gt=0, le=60, description="Coverage radius (minutes).")
    robust: bool = Field(
        default=True, description="True -> lambda_upper (conformal) demand; False -> lambda_point."
    )
    vuln: float | None = Field(default=None, ge=0, le=1, description="Reserved fairness knob.")


class OptimizeRes(BaseModel):
    placement: dict[str, int]
    coverage_pct: float
    exp_resp_min: float | None
    gini: float | None
    basis: Literal["LEARNED+PRESCRIBED"] = "LEARNED+PRESCRIBED"
    proposal: bool = True
    # context echo (handy for the UI + grounding)
    date: str
    shift: int
    p: int
    tau: float
    robust: bool
    status: str | None = None
