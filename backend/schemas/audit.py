"""Schemas for audit log + HITL write endpoints."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from backend.schemas.common import ShiftId


class AuditEntry(BaseModel):
    seq: int
    ts: str
    action: str
    payload: dict[str, Any]
    prev_hash: str
    hash: str


class AuditRes(BaseModel):
    entries: list[AuditEntry]
    integrity: bool
    count: int


class DeploymentReq(BaseModel):
    date: str | None = None
    shift: ShiftId = ShiftId.S1
    placement: dict[str, int] = Field(..., description="corridor_id -> units to publish.")
    note: str | None = None


class DeploymentRes(BaseModel):
    id: str
    status: str = "published"


class OverridePatch(BaseModel):
    reason: str | None = None
    placement: dict[str, int] | None = None
