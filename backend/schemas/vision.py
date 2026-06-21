"""Schemas for POST /vision/verify."""
from __future__ import annotations

from pydantic import BaseModel, Field


class VisionVerifyReq(BaseModel):
    image_b64: str = Field(..., min_length=1)
    claim: str | None = None
    incident_id: str | None = None


class VisionVerifyRes(BaseModel):
    verified: bool
    description: str
    violations: list[str] = Field(default_factory=list)
    confidence: float
    mode: str = "stub-vlm"
    proposal: bool = True