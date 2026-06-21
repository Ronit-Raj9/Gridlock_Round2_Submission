"""POST /deployments (publish, audited)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.audit import DeploymentReq, DeploymentRes
from backend.services import deployment_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


@router.post("/deployments", response_model=DeploymentRes, tags=["hitl"])
def publish_deployment(req: DeploymentReq, ctx: AppCtx = Depends(get_ctx)) -> DeploymentRes:
    try:
        date = resolve_date(ctx, req.date)
        s_int = shift_to_internal(int(req.shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    out = deployment_svc.publish(date, s_int, req.placement, note=req.note)
    return DeploymentRes(**out)
