"""Schemas for GET/PUT /alert-settings."""
from __future__ import annotations

from pydantic import BaseModel, Field


class AlertThresholds(BaseModel):
    watch: float = 1.5
    warning: float = 3.0
    critical: float = 6.0


class AlertSettingsRes(BaseModel):
    thresholds: AlertThresholds
    ack_fatigue_minutes: int = Field(default=15, ge=1, le=120)


class AlertSettingsReq(BaseModel):
    thresholds: AlertThresholds | None = None
    ack_fatigue_minutes: int | None = Field(default=None, ge=1, le=120)