"""Schemas for GET /validation."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class BiasGuardrail(BaseModel):
    status: str
    checks: list[str]
    last_review: str
    reviewer: str


class ValidationRes(BaseModel):
    metrics: dict[str, Any] = Field(default_factory=dict)
    forecast_vs_baselines: list[dict[str, Any]] = Field(default_factory=list)
    forecast_calibration: list[dict[str, Any]] = Field(default_factory=list)
    allocation_pareto: list[dict[str, Any]] = Field(default_factory=list)
    face_validity_hits: list[dict[str, Any]] = Field(default_factory=list)
    allocation_gini: list[dict[str, Any]] = Field(default_factory=list)
    ablation_table: list[dict[str, Any]] = Field(default_factory=list)
    allocation_baselines: list[dict[str, Any]] = Field(default_factory=list)
    kpi_trends: list[dict[str, Any]] = Field(default_factory=list)
    statement: str = "predicts roads/junctions/corridors — never persons"
    basis: str = "LEARNED forecast + PRESCRIBED optimization validation pack"
    dpdp_statement: str = ""
    dpdp_note: str = ""
    bias_statement: str = ""
    bias_guardrail: BiasGuardrail | None = None
    intended_use: str = ""
    prohibited_use: list[str] = Field(default_factory=list)
    grounding_policy: str = ""