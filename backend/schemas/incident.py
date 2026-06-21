"""Schemas for derived incidents + SSE replay events."""
from __future__ import annotations

from pydantic import BaseModel


class Incident(BaseModel):
    id: str
    corridor: int
    corridor_name: str | None = None
    type: str = "Unplanned Micro-Event"
    tier: str  # "critical" | "high" | "watch"
    ts: str    # ISO timestamp (replay clock)
    risk: float | None = None
    acked: bool = False


class IncidentList(BaseModel):
    incidents: list[Incident]
    source: str = "dataset-replay"
    date: str
    shift: int
