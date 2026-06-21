"""Integration stubs — Astram, Hoysala GPS, WhatsApp, Mappls."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter

from backend.schemas.common import OkResp
from backend.schemas.integrations import (
    AstramPushReq,
    AstramStatusRes,
    HoysalaUnit,
    HoysalaUnitsRes,
    MapplsConfigRes,
    WhatsAppPushReq,
)
from backend.services import audit_svc
from backend.settings import settings

router = APIRouter(prefix="/integrations", tags=["integrations"])

_PUSH_QUEUE: list[dict] = []
_LAST_SYNC: dict[str, str] = {}


def _sync_time(provider: str, minutes_ago: int = 2) -> str:
    if provider not in _LAST_SYNC:
        _LAST_SYNC[provider] = (
            datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        ).isoformat()
    return _LAST_SYNC[provider]


def _hoysala_units_fixture() -> list[dict]:
    return [
        {
            "id": f"HY-{i:04d}",
            "callsign": f"Hoysala-{20 + i}",
            "lat": round(12.97 + (i % 5) * 0.02, 4),
            "lon": round(77.59 + (i % 7) * 0.02, 4),
            "status": "patrol" if i % 2 else "responding",
        }
        for i in range(1, 4)
    ]


@router.get("")
def list_integrations() -> dict:
    """Aggregate integration status for the settings UI."""
    now = datetime.now(timezone.utc).isoformat()
    pending = sum(1 for p in _PUSH_QUEUE if p.get("status") == "pending")
    mappls_live = settings.mappls_ready
    return {
        "integrations": [
            {
                "id": "astram",
                "name": "ASTraM",
                "status": "connected",
                "last_sync": _sync_time("astram", 3),
                "description": "BTP incident feed + 15-min officer push",
                "mode": "replay",
            },
            {
                "id": "mappls",
                "name": "Mappls",
                "status": "connected" if mappls_live else "degraded",
                "last_sync": _sync_time("mappls", 8),
                "description": "Basemap, routing, distance matrix",
                "mode": "live" if mappls_live else "fixture",
            },
            {
                "id": "hoysala",
                "name": "Hoysala AVL",
                "status": "connected",
                "last_sync": _sync_time("hoysala", 1),
                "description": "Patrol GPS positions (mock)",
                "mode": "replay",
                "units": _hoysala_units_fixture(),
            },
            {
                "id": "whatsapp",
                "name": "WhatsApp",
                "status": "connected",
                "last_sync": _sync_time("whatsapp", 5),
                "description": "Station group alerts",
                "mode": "replay",
            },
        ],
        "last_sync": now,
        "push_queue": {
            "pending": pending,
            "total": len(_PUSH_QUEUE),
            "last_flush": _sync_time("astram", 1),
        },
    }


@router.post("/{provider}/sync", response_model=OkResp)
def integration_sync(provider: str) -> OkResp:
    _LAST_SYNC[provider] = datetime.now(timezone.utc).isoformat()
    flushed = [p for p in _PUSH_QUEUE if p.get("status") == "pending"]
    for p in flushed:
        p["status"] = "sent"
    audit_svc.record("integration.sync", {
        "provider": provider,
        "flushed": len(flushed),
    })
    return OkResp(ok=True)


@router.post("/{provider}/notify", response_model=OkResp)
def integration_notify(provider: str) -> OkResp:
    _PUSH_QUEUE.append({
        "provider": provider,
        "status": "pending",
        "ts": datetime.now(timezone.utc).isoformat(),
    })
    audit_svc.record("integration.notify", {"provider": provider})
    return OkResp(ok=True)


@router.get("/astram/status", response_model=AstramStatusRes)
def astram_status() -> AstramStatusRes:
    pending = sum(1 for p in _PUSH_QUEUE if p.get("status") == "pending")
    return AstramStatusRes(
        connected=True,
        last_sync=_sync_time("astram"),
        feed="dataset-replay",
        mode="stub",
        push_queue_pending=pending,
    )


@router.post("/astram/push", response_model=OkResp)
def astram_push(req: AstramPushReq) -> OkResp:
    _PUSH_QUEUE.append({
        "provider": "astram",
        "status": "pending",
        "payload_keys": list(req.payload.keys()),
        "ts": datetime.now(timezone.utc).isoformat(),
    })
    audit_svc.record("integration.astram.push", {"payload_keys": list(req.payload.keys())})
    return OkResp(ok=True)


@router.get("/hoysala/units", response_model=HoysalaUnitsRes)
def hoysala_units() -> HoysalaUnitsRes:
    units = [
        HoysalaUnit(unit_id=f"HOY-{i:03d}", corridor_id=i % 21,
                    lat=12.97 + (i % 5) * 0.02, lon=77.59 + (i % 7) * 0.02,
                    status="available" if i % 3 else "en_route")
        for i in range(8)
    ]
    return HoysalaUnitsRes(units=units, last_sync=_sync_time("hoysala"))


@router.post("/whatsapp/push", response_model=OkResp)
def whatsapp_push(req: WhatsAppPushReq) -> OkResp:
    _PUSH_QUEUE.append({
        "provider": "whatsapp",
        "status": "pending",
        "recipients": len(req.recipients),
        "ts": datetime.now(timezone.utc).isoformat(),
    })
    audit_svc.record("integration.whatsapp.push", {
        "recipients": len(req.recipients),
        "message_len": len(req.message),
    })
    return OkResp(ok=True)


@router.get("/mappls/config", response_model=MapplsConfigRes)
def mappls_config() -> MapplsConfigRes:
    return MapplsConfigRes(
        api_key_configured=bool(settings.mappls_token or settings.mappls_rest_key),
        tile_url="https://apis.mappls.com/advancedmaps/v1/{key}/tile/{z}/{x}/{y}.png",
        attribution="© Mappls / Praharī",
        mode="live" if settings.mappls_ready else "stub",
        last_sync=_sync_time("mappls", 10),
    )