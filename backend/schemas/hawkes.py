"""Schemas for GET /hawkes (cascade risk stub)."""
from __future__ import annotations

from pydantic import BaseModel


class HawkesFlag(BaseModel):
    corridor_id: int
    corridor_name: str | None = None
    cascade_risk: float
    trigger_corridor: int | None = None
    flag: bool


class HawkesRes(BaseModel):
    flags: list[HawkesFlag]
    date: str
    shift: int
    mode: str = "hawkes"