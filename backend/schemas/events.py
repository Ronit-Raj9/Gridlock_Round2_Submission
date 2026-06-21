"""Real-event feed schemas (Praharī live-replay).

Source = the anonymized Astram event CSV (``PATHS["data_csv"]``). Roads, not
persons: the vehicle plate (``veh_no``) is dropped — never serialized. The
:class:`Event` shape is FROZEN; the frontend builds its replay timeline against
exactly these keys.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

Tier = Literal["critical", "high", "watch"]


class Event(BaseModel):
    """One real incident, replayed at its real timestamp. FROZEN shape."""

    id: str
    corridor_id: int | None = None
    corridor_name: str | None = None
    ts_start: str                      # ISO-8601 (UTC)
    ts_end: str | None = None
    resolved_at: str | None = None
    lat: float
    lon: float
    end_lat: float | None = None
    end_lon: float | None = None
    type: str
    cause: str | None = None
    veh_type: str | None = None
    reason_breakdown: str | None = None
    priority: int | str | None = None
    requires_road_closure: bool = False
    status: str | None = None
    zone: str | None = None
    junction: str | None = None
    tier: Tier


class EventsResp(BaseModel):
    """``GET /events?date=YYYY-MM-DD`` — events for one day, sorted by ts_start."""

    date: str
    events: list[Event]


class EventsMeta(BaseModel):
    """``GET /events/meta`` — replay index. ``best_day`` is the demo default."""

    best_day: str | None = None
    dates: list[str]
    counts_by_date: dict[str, int]
