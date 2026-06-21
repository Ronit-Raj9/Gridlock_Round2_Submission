"""Schemas for GET /briefing (shift briefing)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class BriefingRes(BaseModel):
    summary_text: str
    orders: list[dict[str, Any]]
    grounded: bool
    mode: str = "template"  # "template" | "llm"
    date: str
    shift: int
