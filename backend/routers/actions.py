"""GET /actions + POST /actions/{id}/approve|override."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.actions import ActionOverrideReq, ActionsRes
from backend.schemas.common import OkResp, ShiftId
from backend.services import actions_svc, audit_svc
from backend.util import BadRequest, resolve_date, shift_to_api, shift_to_internal

router = APIRouter()


@router.get("/actions", response_model=ActionsRes, tags=["compute"])
async def list_actions(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
    p: int | None = Query(default=None, ge=1, le=200),
    tau: float = Query(default=12.0, gt=0, le=60),
    robust: bool = Query(default=True),
) -> ActionsRes:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    budget = int(p) if p is not None else int(ctx.cfg.p_units)

    out = await run_in_threadpool(
        actions_svc.recommend, ctx, d, s_int, budget, float(tau), bool(robust),
    )
    out["shift"] = shift_to_api(out["shift"])
    return ActionsRes(**out)


@router.post("/actions/{action_id}/approve", response_model=OkResp, tags=["hitl"])
def approve_action(action_id: str) -> OkResp:
    audit_svc.record("action.approve", {"action_id": action_id})
    return OkResp(ok=True)


@router.post("/actions/{action_id}/override", response_model=OkResp, tags=["hitl"])
def override_action(action_id: str, body: ActionOverrideReq) -> OkResp:
    audit_svc.record("action.override", {"action_id": action_id, "reason": body.reason})
    return OkResp(ok=True)