"""Schemas for integration stub endpoints."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AstramStatusRes(BaseModel):
    connected: bool
    last_sync: str
    feed: str = "dataset-replay"
    mode: str = "stub"
    push_queue_pending: int = 0


class AstramPushReq(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)


class HoysalaUnit(BaseModel):
    unit_id: str
    corridor_id: int
    lat: float
    lon: float
    status: str = "available"


class HoysalaUnitsRes(BaseModel):
    units: list[HoysalaUnit]
    source: str = "mock-gps"
    last_sync: str | None = None


class WhatsAppPushReq(BaseModel):
    message: str
    recipients: list[str] = Field(default_factory=list)


class MapplsConfigRes(BaseModel):
    api_key_configured: bool
    tile_url: str
    attribution: str
    mode: str = "stub"
    last_sync: str | None = None