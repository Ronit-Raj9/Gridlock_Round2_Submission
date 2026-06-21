"""Schemas for POST /draft-order."""
from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class DraftOrderReq(BaseModel):
    date: str | None = None
    shift: ShiftId = ShiftId.S1
    type: str = Field(..., pattern="^(deployment|bandobast)$")
    corridor: int | None = None
    event: str | None = None


class DraftOrderRes(BaseModel):
    order_text: str
    type: str
    date: str
    shift: int
    mode: str = "template"
    proposal: bool = True
    basis: str = "LEARNED+PRESCRIBED"