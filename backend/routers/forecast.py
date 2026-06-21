"""GET /forecast?date&shift — LEARNED demand rows for one (date, shift)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from starlette.concurrency import run_in_threadpool

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.forecast import ForecastRow
from backend.services import forecast_svc

router = APIRouter(tags=["forecast"])


@router.get("/forecast", response_model=list[ForecastRow])
async def get_forecast(
    date: str | None = Query(None, description="YYYY-MM-DD; default = first demo date"),
    shift: int = Query(1, ge=1, le=3, description="API shift 1/2/3 (06-14/14-22/22-06)"),
    ctx: AppCtx = Depends(get_ctx),
) -> list[ForecastRow]:
    rows = await run_in_threadpool(forecast_svc.get_forecast, ctx, date, shift)
    return [ForecastRow(**r) for r in rows]
