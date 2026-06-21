"""POST /simulate — score a placement vs the no-action baseline."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.simulate import SimRes
from backend.schemas.simulate import SimReq
from backend.services import simulate_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.post("/simulate", response_model=SimRes, tags=["compute"])
async def simulate(req: SimReq, ctx: AppCtx = Depends(get_ctx)) -> SimRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    out = await run_in_threadpool(
        simulate_svc.simulate, ctx, date, s_int, req.placement,
        req.p, req.tau, bool(req.robust),
    )
    return SimRes(**out)
