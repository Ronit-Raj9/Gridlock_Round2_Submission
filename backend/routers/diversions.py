"""GET /diversions — full diversion plan list (diversions.json passthrough).

Thin read over ``ctx.diversions`` (no recompute). Each value carries
primary/alt/preempt/barricade/src/dst/stretch_min. Graceful when missing: {}.
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx

router = APIRouter(tags=["divert"])


@router.get("/diversions")
def diversions(ctx: AppCtx = Depends(get_ctx)) -> dict[str, Any]:
    """All precomputed diversion plans keyed by closed corridor_id."""
    return ctx.diversions or {}
