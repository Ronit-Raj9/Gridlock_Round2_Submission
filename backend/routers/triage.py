"""POST /triage — classify incident type + priority."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.triage import TriageReq, TriageRes
from backend.services import triage_svc

router = APIRouter()


def _corridor_from_incident(incident_id: str) -> int | None:
    parts = incident_id.split("-")
    try:
        return int(parts[-1])
    except ValueError:
        return None


def _corridor_name(ctx: AppCtx, corridor_id: int | None) -> str | None:
    if corridor_id is None:
        return None
    names = (ctx.pc_ctx or {}).get("names") or {}
    return names.get(corridor_id) or names.get(str(corridor_id))


@router.post("/triage", response_model=TriageRes, tags=["ai"])
async def triage(req: TriageReq, ctx: AppCtx = Depends(get_ctx)) -> TriageRes:
    cid = _corridor_from_incident(req.incident_id)
    cname = _corridor_name(ctx, cid)
    out = await run_in_threadpool(
        triage_svc.classify,
        req.incident_id,
        req.description,
        corridor_name=cname,
    )
    return TriageRes(**out)