"""GET /clearance/{corridor_id} — predicted clearance minutes (F9)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.clearance import ClearanceRes, ClearanceRow
from backend.schemas.common import ShiftId
from backend.services import ml_signals_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.get("/clearance", response_model=list[ClearanceRow], tags=["forecast"])
def clearance_list(ctx: AppCtx = Depends(get_ctx)) -> list[ClearanceRow]:
    """Per-corridor expected clearance minutes (from clearance_corridor.parquet)."""
    df = ctx.clearance_corridor
    if df is None or df.empty:
        return []
    return [
        ClearanceRow(
            corridor_id=int(r["corridor_id"]),
            exp_clearance_min=float(r["exp_clearance_min"]),
            n_events=int(r["n_events"]),
        )
        for r in df.to_dict("records")
    ]


def _clearance(ctx: AppCtx, corridor_id: int, cause_group: str | None) -> dict:
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    minutes = ml_signals_svc.clearance_for_corridor(ctx, int(corridor_id))
    return {
        "corridor_id": int(corridor_id),
        "corridor_name": names.get(int(corridor_id)) or names.get(str(corridor_id)),
        "predicted_clearance_min": minutes,
        "cause_group": cause_group,
    }


@router.get("/clearance/{corridor_id}", response_model=ClearanceRes, tags=["forecast"])
async def clearance(
    corridor_id: int,
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
    cause_group: str | None = Query(
        default=None,
        description="breakdown|road_defect|weather|civic_event|accident|others",
    ),
) -> ClearanceRes:
    try:
        resolve_date(ctx, date)
        shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(_clearance, ctx, int(corridor_id), cause_group)
    return ClearanceRes(**out)