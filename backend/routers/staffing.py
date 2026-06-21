"""GET /staffing?date&shift — PRESCRIBED Erlang-C staffing per corridor."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from starlette.concurrency import run_in_threadpool

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.staffing import StaffingRow
from backend.services import staffing_svc

router = APIRouter(tags=["staffing"])


@router.get("/staffing", response_model=list[StaffingRow])
async def get_staffing(
    date: str | None = Query(None, description="YYYY-MM-DD; validated, not a filter (staffing is per shift)"),
    shift: int = Query(1, ge=1, le=3, description="API shift 1/2/3"),
    ctx: AppCtx = Depends(get_ctx),
) -> list[StaffingRow]:
    rows = await run_in_threadpool(staffing_svc.get_staffing, ctx, date, shift)
    return [StaffingRow(**r) for r in rows]
