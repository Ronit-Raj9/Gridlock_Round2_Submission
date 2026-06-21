"""GET /anomalies — corridors where lambda_upper > 2× median."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.anomalies import AnomaliesRes
from backend.schemas.common import ShiftId
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


def _severity(ratio: float) -> str:
    if ratio >= 4.0:
        return "critical"
    if ratio >= 2.5:
        return "warning"
    return "watch"


def _anomalies(ctx: AppCtx, date: str, s_int: int) -> dict:
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    fc = ctx.forecast
    items: list[dict] = []
    median = 0.0
    if fc is not None:
        sub = fc[(fc["date"] == date) & (fc["shift_id"] == int(s_int))]
        if not sub.empty:
            median = float(sub["lambda_upper"].median())
            threshold = median * 2.0
            flagged = sub[sub["lambda_upper"] > threshold].sort_values("lambda_upper", ascending=False)
            for row in flagged.itertuples():
                upper = float(row.lambda_upper)
                ratio = upper / median if median > 0 else upper
                cid = int(row.corridor_id)
                items.append({
                    "corridor_id": cid,
                    "corridor_name": names.get(cid) or names.get(str(cid)),
                    "lambda_upper": round(upper, 4),
                    "median": round(median, 4),
                    "ratio": round(ratio, 3),
                    "severity": _severity(ratio),
                })
    return {
        "anomalies": items,
        "date": date,
        "shift": int(s_int),
        "median_lambda_upper": round(median, 4),
    }


@router.get("/anomalies", response_model=AnomaliesRes, tags=["forecast"])
async def anomalies(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
) -> AnomaliesRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = await run_in_threadpool(_anomalies, ctx, d, s_int)
    return AnomaliesRes(**out)