"""Schemas for GET /clearance/{corridor_id}."""
from __future__ import annotations

from pydantic import BaseModel


class ClearanceRes(BaseModel):
    corridor_id: int
    corridor_name: str | None = None
    predicted_clearance_min: float
    cause_group: str | None = None
    basis: str = "LEARNED+PRESCRIBED"
    proposal: bool = True