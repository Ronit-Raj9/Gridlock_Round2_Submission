"""GET/PUT /alert-settings — tier thresholds + ack fatigue."""
from __future__ import annotations

from fastapi import APIRouter

from backend.schemas.alert_settings import AlertSettingsReq, AlertSettingsRes
from backend.services import alert_settings_svc

router = APIRouter()


@router.get("/alert-settings", response_model=AlertSettingsRes, tags=["realtime"])
def get_alert_settings() -> AlertSettingsRes:
    return AlertSettingsRes(**alert_settings_svc.get_settings())


@router.put("/alert-settings", response_model=AlertSettingsRes, tags=["realtime"])
def put_alert_settings(req: AlertSettingsReq) -> AlertSettingsRes:
    thresholds = req.thresholds.model_dump() if req.thresholds is not None else None
    out = alert_settings_svc.update_settings(thresholds, req.ack_fatigue_minutes)
    return AlertSettingsRes(**out)