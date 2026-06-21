"""Schemas for GET /actions and HITL approve/override."""
from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class ActionItem(BaseModel):
    id: str
    rank: int
    title: str
    corridor_id: int
    corridor_name: str
    units: int
    eta_min: float | None = None
    confidence: float = Field(..., ge=0, le=1)
    why: list[str]
    abstain: bool = False


class ActionsRes(BaseModel):
    actions: list[ActionItem]
    date: str
    shift: int
    p: int | None = None
    tau: float | None = None
    robust: bool | None = None
    proposal: bool = True


class ActionOverrideReq(BaseModel):
    reason: str = Field(..., min_length=1, description="Human override justification.")