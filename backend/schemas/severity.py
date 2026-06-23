"""Schemas for GET /severity and GET /severity/events.

Thin read over ``severity_corridor.parquet`` / ``severity_events.parquet`` —
roads/junctions only (no person fields). Severity is a LEARNED classifier output.
"""
from __future__ import annotations

from pydantic import BaseModel


class SeverityRow(BaseModel):
    """One corridor's severity summary (from severity_corridor.parquet)."""

    corridor_id: int
    severity_index: float
    n_events: int
    share_elevated: float
    share_critical: float


class SeverityEvent(BaseModel):
    """One event's severity prediction + its top drivers (from severity_events)."""

    event_id: int
    corridor_id: int
    pred_class: int
    pred_label: str
    proba_low: float
    proba_elevated: float
    proba_critical: float
    top_drivers: list[str] = []


class SeverityEventsRes(BaseModel):
    """Paged severity-event list for the incident 'why' drawer."""

    events: list[SeverityEvent] = []
