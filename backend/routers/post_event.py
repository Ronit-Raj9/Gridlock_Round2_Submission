"""GET /post-event — after-action report (post_event_report.json passthrough).

Thin read over ``ctx.post_event`` (no recompute). Graceful when missing: empty
blocks so the after-action page degrades instead of 500-ing.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.post_event import PostEventRes

router = APIRouter(tags=["trust"])


@router.get("/post-event", response_model=PostEventRes)
def post_event(ctx: AppCtx = Depends(get_ctx)) -> PostEventRes:
    """Forecast / severity / clearance reconciliation + ranked lessons."""
    rep = ctx.post_event or {}
    return PostEventRes(
        forecast=rep.get("forecast", {}) or {},
        severity=rep.get("severity", {}) or {},
        clearance=rep.get("clearance", {}) or {},
        lessons=rep.get("lessons", []) or [],
    )
