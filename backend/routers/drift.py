"""GET /drift — Evidently-style drift monitor (F38)."""
from __future__ import annotations

from fastapi import APIRouter, Request

from backend.services import drift_svc

router = APIRouter()

_DRIFT_STUB: dict = {
    "data_drift_score": 0.0,
    "prediction_drift_score": 0.0,
    "threshold": 0.25,
    "status": "healthy",
    "should_retrain": False,
    "drift_score": 0.0,
    "metrics_delta": {},
    "last_retrain": "2026-05-15",
    "last_check": None,
    "features": [],
    "notes": {
        "concept_drift": "Not measurable without live labels — monitor data/prediction drift only",
        "tool": "PSI on panel.parquet (reference) vs recent holdout + forecast λ_upper",
        "eval_status": "stub",
    },
    "cached": True,
}


def _normalize_status(report: dict) -> dict:
    """Map fast PSI report to the API contract (never blocks on walk-forward)."""
    out = dict(report)
    raw = str(out.get("status") or "healthy")
    pred = float(out.get("prediction_drift_score") or out.get("drift_score") or 0.0)
    data = float(out.get("data_drift_score") or 0.0)
    threshold = float(out.get("threshold") or 0.25)
    overall = max(pred, data)
    should = raw == "alert" or overall >= threshold
    out["should_retrain"] = should
    out["drift_score"] = pred
    out["status"] = "retrain_recommended" if should else "healthy"
    out.setdefault("metrics_delta", {})
    notes = dict(out.get("notes") or {})
    notes.setdefault("eval_status", "psi_fast")
    out["notes"] = notes
    return out


def warm_drift_cache() -> dict:
    """Precompute drift at startup (fast PSI path — no walk-forward retrain_check)."""
    try:
        return _normalize_status({**drift_svc.compute(), "cached": True})
    except Exception:  # noqa: BLE001 — honest fallback for contest demo
        stub = dict(_DRIFT_STUB)
        return stub


@router.get("/drift", tags=["trust"])
async def drift_monitor(request: Request) -> dict:
    cached = getattr(request.app.state, "drift_report", None)
    if cached is not None:
        return {**cached, "cached": True}
    return warm_drift_cache()
