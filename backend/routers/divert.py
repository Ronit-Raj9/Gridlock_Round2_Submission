"""POST /divert — detour + IRC SP:55 barricade + signal-preempt (proposal)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.divert import DivertReq, DivertRes
from backend.services import divert_svc

router = APIRouter()


@router.post("/divert", response_model=DivertRes, tags=["compute"])
async def divert(req: DivertReq, ctx: AppCtx = Depends(get_ctx)) -> DivertRes:
    out = await run_in_threadpool(
        divert_svc.divert, ctx, int(req.closed_corridor), req.src, req.dst
    )
    return DivertRes(**out)
