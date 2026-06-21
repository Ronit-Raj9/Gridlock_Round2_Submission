"""Schemas for POST /advisory."""
from __future__ import annotations

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class AdvisoryReq(BaseModel):
    closed_corridor: int | None = Field(default=None, description="Corridor_id that is closed.")
    order_text: str | None = Field(default=None, description="Optional bandobast order to wrap.")
    date: str | None = None
    shift: ShiftId | None = None


class AdvisoryRes(BaseModel):
    text: str
    closed_corridor: int
    corridor_name: str
    alternates: list[str] = Field(default_factory=list)
    timings: str = ""
    social_ready: bool = True
    channels: list[str] = Field(default_factory=lambda: ["X", "WhatsApp", "ASTraM"])
    hashtags: list[str] = Field(default_factory=list)
    mode: str = "template"
    basis: str = "PRESCRIBED (diversion plan)"
    proposal: bool = True