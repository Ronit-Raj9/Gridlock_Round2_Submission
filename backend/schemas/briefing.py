"""Schemas for GET /briefing (shift briefing)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class BriefingRes(BaseModel):
    summary_text: str
    orders: list[dict[str, Any]]
    grounded: bool
    mode: str = "template"  # "template" | "llm"
    date: str
    shift: int


class BriefingApproveReq(BaseModel):
    date: str | None = Field(default=None, description="Forecast date (YYYY-MM-DD).")
    shift: ShiftId = ShiftId.S1
    id: str | None = Field(default=None, description="Optional briefing id to approve.")


class BriefingApproveRes(BaseModel):
    ok: bool = True
    id: str
    status: str = "approved"
    published_at: str
