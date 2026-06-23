"""GET /model-card — metrics + honesty statement (roads, not persons).

GET /model-card/calibration — reliability-diagram inputs (isotonic calibration).
Both are thin reads over ``ctx.metrics`` / ``ctx.alloc_summary`` (no recompute).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.model import CalibrationRes

router = APIRouter()


@router.get("/model-card", tags=["trust"])
def model_card(ctx: AppCtx = Depends(get_ctx)) -> dict:
    metrics = ctx.metrics or {}
    summ = ctx.alloc_summary or {}
    # honest headline placement method from the shipped allocation summary (not hardcoded)
    headline = (
        summ.get("headline_method")
        or (summ.get("or_robustness") or {}).get("headline_method")
        or "mclp"
    )
    return {
        "metrics": metrics,
        "blend_w": metrics.get("blend_w", {}),
        "statement": "predicts roads/junctions/corridors, never persons",
        "basis": "predict-then-optimize (LEARNED forecast + PRESCRIBED optimization)",
        "notes": {
            "forecast": "LEARNED (modeled incident risk, not measured delay)",
            "placement_diversion_staffing": (
                f"PRESCRIBED by optimization ({str(headline).upper()} placement / "
                "Erlang-C staffing / rule-based detour)"
            ),
            "response_times": "modeled (Larson 2-level approximation), to be confirmed by the duty officer",
            "data_scope": "dataset-only (contest); no external/live feed ingested",
        },
    }


@router.get("/model-card/calibration", response_model=CalibrationRes, tags=["trust"])
def calibration(ctx: AppCtx = Depends(get_ctx)) -> CalibrationRes:
    """Reliability table + before/after slope & MAE (isotonic calibration fix)."""
    cal = (ctx.metrics or {}).get("calibration", {}) or {}
    return CalibrationRes(
        method=cal.get("method"),
        bin_table=cal.get("bin_table", []) or [],
        bin_mae_before=cal.get("bin_mae_before"),
        bin_mae_after=cal.get("bin_mae_after"),
        slope_before=cal.get("calibration_slope_before"),
        slope_after=cal.get("calibration_slope_after"),
    )
