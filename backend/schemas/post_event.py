"""Schema for GET /post-event — after-action report (post_event_report.json).

Passthrough of the four report blocks. Shapes are nested+heterogeneous, so each
block is a dict; the frontend after-action page reads the documented sub-keys
(forecast{per_corridor}, severity{by_cause}, clearance{worst_corridors}, lessons[]).
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class PostEventRes(BaseModel):
    forecast: dict[str, Any] = {}
    severity: dict[str, Any] = {}
    clearance: dict[str, Any] = {}
    lessons: list[dict[str, Any]] = []
