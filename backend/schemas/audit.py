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
    placement: dict[str, int] | None = Field(
        default=None,
        description="corridor_id -> units to publish; omitted -> derive from optimize/shift-plan.",
    )
    p: int | None = Field(default=None, ge=1, le=200, description="Budget when deriving placement.")
    tau: float | None = Field(default=None, gt=0, le=60, description="Coverage radius when deriving.")
    robust: bool = Field(default=True, description="Use lambda_upper when deriving placement.")
    note: str | None = None


class DeploymentRes(BaseModel):
    id: str
    status: str = "published"


class OverridePatch(BaseModel):
    reason: str | None = None
    placement: dict[str, int] | None = None
