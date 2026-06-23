"""GET /incidents (derived replay list) + POST /incidents/{id}/ack (audited)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import OkResp, ShiftId
from backend.schemas.incident import IncidentList
from backend.services import alerts_svc, audit_svc
from backend.util import BadRequest, resolve_date, shift_to_api, shift_to_internal

router = APIRouter()


@router.get("/incidents", response_model=IncidentList, tags=["realtime"])
def list_incidents(
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
) -> IncidentList:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))
    incidents = alerts_svc.derive_incidents(ctx, d, s_int)
    return IncidentList(incidents=incidents, source="dataset-replay", date=d, shift=shift_to_api(s_int))


@router.post("/incidents/{incident_id}/ack", response_model=OkResp, tags=["realtime"])
def ack_incident(incident_id: str, ctx: AppCtx = Depends(get_ctx)) -> OkResp:
    audit_svc.record("incident.ack", {"incident_id": incident_id})
    return OkResp(ok=True)
