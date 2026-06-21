"""Schemas for POST /triage."""
from __future__ import annotations

from pydantic import BaseModel, Field


class TriageReq(BaseModel):
    incident_id: str = Field(..., min_length=1)
    description: str | None = None


class TriageRes(BaseModel):
    incident_id: str
    category: str
    priority: str
    route_to: str
    summary: str
    suggested_actions: list[str] = Field(default_factory=list)
    confidence: float
    mode: str = "rules"
    proposal: bool = True