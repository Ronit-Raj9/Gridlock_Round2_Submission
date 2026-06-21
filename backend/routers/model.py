"""GET /model-card — metrics + honesty statement (roads, not persons)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx

router = APIRouter()


@router.get("/model-card", tags=["trust"])
def model_card(ctx: AppCtx = Depends(get_ctx)) -> dict:
    return {
        "metrics": ctx.metrics or {},
        "statement": "predicts roads/junctions/corridors, never persons",
        "basis": "predict-then-optimize (LEARNED forecast + PRESCRIBED optimization)",
        "notes": {
            "forecast": "LEARNED (modeled incident risk, not measured delay)",
            "placement_diversion_staffing": "PRESCRIBED by optimization (MEXCLP / Erlang-C / rule-based detour)",
            "response_times": "modeled (Larson 2-level approximation), to be confirmed by the duty officer",
            "data_scope": "dataset-only (contest); no external/live feed ingested",
        },
    }
