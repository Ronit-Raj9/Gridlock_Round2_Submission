"""Schemas for POST /green-corridor/plan."""
from __future__ import annotations

from pydantic import BaseModel, Field


class GreenCorridorConflict(BaseModel):
    detected: bool
    junction: str | None = None
    resolution: str | None = None
    priority: str | None = None


class GreenCorridorReq(BaseModel):
    origin_corridor: int = Field(..., ge=0)
    dest_corridor: int = Field(..., ge=0)
    priority: str = Field(..., pattern="^(ambulance|vip|both)$")
    conflict_corridor: int | None = None


class GreenCorridorRes(BaseModel):
    route: list[int]
    route_names: list[str]
    junctions: list[str]
    preempt: list[int]
    eta_min: float
    conflict: GreenCorridorConflict | None = None
    priority: str | None = None
    proposal: bool = True
    basis: str = "PRESCRIBED (signal preempt playbook)"