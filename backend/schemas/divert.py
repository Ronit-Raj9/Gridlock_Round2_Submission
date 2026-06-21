"""Schemas for POST /divert (diversion + barricade + signal-preempt)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class DivertReq(BaseModel):
    closed_corridor: int = Field(..., description="Corridor_id that is closed.")
    src: int | None = Field(default=None, description="Detour origin (optional).")
    dst: int | None = Field(default=None, description="Detour destination (optional).")


class DivertRes(BaseModel):
    closed_corridor: int
    primary: list[int]
    alt: list[int]
    barricade: dict[str, Any]
    preempt: list[int]
    src: int | None = None
    dst: int | None = None
    stretch_min: dict[str, Any] | None = None
    source: str = Field(default="computed", description="'precomputed' | 'computed'")
    basis: str = "PRESCRIBED (rule-based detour + IRC SP:55)"
    proposal: bool = True
