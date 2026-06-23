"""GET /allocation — unit placement table (allocation.parquet, filtered).

Thin read over ``ctx.allocation`` (no recompute). Filter by date/shift/p.
``shift`` is the API id (1/2/3) -> internal 0/1/2 via util.shift_to_internal.
Graceful when missing/empty: [].
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.common import ShiftId
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter(tags=["optimize"])


@router.get("/allocation")
def allocation(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
    p: int = Query(default=8, ge=1),
) -> list[dict]:
    """Per-corridor unit allocation for a (date, shift, p)."""
    df = ctx.allocation
    if df is None or df.empty:
        return []
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    sub = df[(df["date"] == d) & (df["shift_id"] == s_int) & (df["p"] == int(p))]
    out: list[dict] = []
    for r in sub.to_dict("records"):
        out.append({
            "corridor_id": int(r["corridor_id"]),
            "units": int(r["units"]),
            "covered": bool(r["covered"]),
            "exp_resp_min": (None if r.get("exp_resp_min") is None else float(r["exp_resp_min"])),
        })
    return out
