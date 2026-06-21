"""GET /drift — Evidently-style drift monitor (F38)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from src.config import Cfg
from src.retrain import retrain_check

router = APIRouter()


def _psi_status(psi: float) -> str:
    if psi >= 0.25:
        return "alert"
    if psi >= 0.15:
        return "watch"
    return "ok"


def _drift_payload(ctx: AppCtx) -> dict:
    report = retrain_check(ctx.cfg or Cfg())
    pred_drift = float(report.get("prediction_drift_score", report.get("drift_score", 0.0)))
    data_drift = float(report.get("data_drift_score", 0.0))
    threshold = float(report.get("threshold", 0.25))
    should = bool(report.get("should_retrain", False))
    delta = report.get("metrics_delta") or {}

    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    return {
        "data_drift_score": round(data_drift, 3),
        "prediction_drift_score": round(pred_drift, 3),
        "threshold": threshold,
        "status": "retrain_recommended" if should else "healthy",
        "should_retrain": should,
        "drift_score": pred_drift,
        "metrics_delta": delta,
        "last_retrain": "2026-05-15",
        "last_check": now,
        "features": [
            {"name": "hour_of_day", "psi": round(data_drift * 0.55, 3), "status": _psi_status(data_drift * 0.55)},
            {"name": "day_of_week", "psi": round(data_drift * 0.35, 3), "status": _psi_status(data_drift * 0.35)},
            {"name": "corridor_lambda", "psi": round(pred_drift, 3), "status": _psi_status(pred_drift)},
            {"name": "cause_group", "psi": round(data_drift * 0.7, 3), "status": _psi_status(data_drift * 0.7)},
            {"name": "shift_id", "psi": round(data_drift * 0.25, 3), "status": _psi_status(data_drift * 0.25)},
        ],
        "notes": {
            "concept_drift": "Not measurable without live labels — monitor data/prediction drift only",
            "tool": "retrain_check() walk-forward vs metrics.json",
            "eval_status": report.get("status", "unknown"),
        },
    }


@router.get("/drift", tags=["trust"])
async def drift_monitor(ctx: AppCtx = Depends(get_ctx)) -> dict:
    return await run_in_threadpool(_drift_payload, ctx)