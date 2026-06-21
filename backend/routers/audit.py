"""GET /audit — hash-chain entries + integrity check."""
from __future__ import annotations

from fastapi import APIRouter, Query

from backend.schemas.audit import AuditRes
from backend.services import audit_svc

router = APIRouter()


@router.get("/audit", response_model=AuditRes, tags=["trust"])
def get_audit(limit: int = Query(default=200, ge=1, le=5000)) -> AuditRes:
    entries = audit_svc.all_entries()
    integrity = audit_svc.integrity()  # verify the FULL chain before truncating
    shown = entries[-limit:]
    return AuditRes(entries=shown, integrity=integrity, count=len(entries))
