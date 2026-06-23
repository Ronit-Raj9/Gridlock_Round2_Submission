"""POST /optimize — MEXCLP placement proposal (LEARNED+PRESCRIBED, HITL)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.optimize import OptimizeReq, OptimizeRes
from backend.services import optimize_svc
from backend.util import BadRequest, resolve_date, shift_to_api, shift_to_internal

router = APIRouter()


@router.post("/optimize", response_model=OptimizeRes, tags=["compute"])
async def optimize(req: OptimizeReq, ctx: AppCtx = Depends(get_ctx)) -> OptimizeRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    out = await run_in_threadpool(
        optimize_svc.solve, ctx, date, s_int, int(req.p), float(req.tau), bool(req.robust)
    )
    out["shift"] = shift_to_api(out["shift"])
    return OptimizeRes(**out)
