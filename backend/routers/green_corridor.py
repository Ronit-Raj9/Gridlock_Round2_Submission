"""POST /green-corridor/plan — route + conflict resolver."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.green_corridor import GreenCorridorReq, GreenCorridorRes
from backend.services import green_corridor_svc

router = APIRouter()


def _corridor_names(ctx: AppCtx) -> dict:
    pc = ctx.pc_ctx or {}
    return pc.get("names") or {}


@router.post("/green-corridor/plan", response_model=GreenCorridorRes, tags=["compute"])
async def green_corridor_plan(
    req: GreenCorridorReq,
    ctx: AppCtx = Depends(get_ctx),
) -> GreenCorridorRes:
    out = await run_in_threadpool(
        green_corridor_svc.plan,
        req.origin_corridor,
        req.dest_corridor,
        req.priority,
        names=_corridor_names(ctx),
        conflict_corridor=req.conflict_corridor,
    )
    return GreenCorridorRes(**out)