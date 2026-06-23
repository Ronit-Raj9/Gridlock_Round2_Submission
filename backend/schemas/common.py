"""Shared schemas (Pydantic v2).

Roads, not persons: ``Corridor`` carries no person/demographic fields. ``Problem``
is RFC-7807 (problem+json) for every error response. API shift ids are 1/2/3
(internal 0/1/2 — see :mod:`backend.util`).
"""
from __future__ import annotations

from enum import IntEnum

from pydantic import BaseModel, Field


class ShiftId(IntEnum):
    """API shift id. 1 = 06-14, 2 = 14-22, 3 = 22-06 (IST)."""

    S1 = 1
    S2 = 2
    S3 = 3


class Corridor(BaseModel):
    """A monitored corridor/junction (no person fields — enforced by type)."""

    id: int
    name: str
    lat: float
    lon: float
    zone: str | None = None
    betweenness: float | None = None
    dist_bottleneck_km: float | None = None


class Problem(BaseModel):
    """RFC-7807 problem+json."""

    type: str = "about:blank"
    title: str
    status: int
    detail: str | None = None


class OkResp(BaseModel):
    """Generic acknowledgement."""

    ok: bool = True


class HealthResp(BaseModel):
    status: str = "ok"


class ReadyResp(BaseModel):
    ready: bool = Field(..., description="True once artifacts are loaded into app.state")
