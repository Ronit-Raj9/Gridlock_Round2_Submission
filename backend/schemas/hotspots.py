"""Schemas for GET /hotspots."""
from __future__ import annotations

from pydantic import BaseModel, Field


class HotspotItem(BaseModel):
    corridor_id: int
    corridor_name: str | None = None
    lambda_upper: float
    rank: int


class HotspotsRes(BaseModel):
    hotspots: list[HotspotItem]
    date: str
    shift: int
    k: int