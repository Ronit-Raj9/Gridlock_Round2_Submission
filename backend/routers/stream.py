"""GET /stream/alerts — SSE dataset replay (NOT a live feed).

Walks the deterministic incident sequence from ``alerts_svc.derive_incidents`` on
an accelerated asyncio timer, emitting:
  * ``incident.new``  {corridor, corridor_name, type, tier, ts, risk}
  * ``alert.tier``    proactive forecast spike alerts (anomaly_agent_svc)
  * ``kpi.update``    {coverage, exp_resp, units, open}   (periodic)
plus SSE comment heartbeats so proxies keep the connection open. Cancels cleanly
when the client disconnects. Every payload is clearly labeled ``replay: true``.
"""
from __future__ import annotations

import asyncio

import orjson
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sse_starlette.sse import EventSourceResponse

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.services import alerts_svc, anomaly_agent_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter()


def _dumps(obj: dict) -> str:
    return orjson.dumps(obj).decode("utf-8")


async def _event_gen(request: Request, ctx: AppCtx, date: str, s_int: int,
                     interval: float, kpi_every: int):
    """Yield SSE events for the replay. Stops on client disconnect."""
    incidents = alerts_svc.derive_incidents(ctx, date, s_int)
    proactive = anomaly_agent_svc.scan(ctx, date, s_int)

    yield {
        "event": "stream.open",
        "data": _dumps({
            "replay": True,
            "source": "dataset-replay",
            "date": date,
            "shift": s_int,
            "n_incidents": len(incidents),
            "n_proactive_alerts": len(proactive),
            "note": "Accelerated replay of dataset-derived risk — not a live feed.",
        }),
    }

    opened = 0
    alert_idx = 0
    for i, inc in enumerate(incidents):
        if await request.is_disconnected():
            break
        opened += 1
        payload = dict(inc)
        payload["replay"] = True
        yield {"event": "incident.new", "data": _dumps(payload)}

        tier = payload.get("tier", "watch")
        yield {
            "event": "alert.tier",
            "data": _dumps({
                "replay": True,
                "tier": tier,
                "corridor_id": payload.get("corridor"),
                "corridor_name": payload.get("corridor_name"),
                "message": f"{tier.upper()} alert on {payload.get('corridor_name') or payload.get('corridor')}",
                "risk": payload.get("risk"),
                "ts": payload.get("ts"),
            }),
        }

        if alert_idx < len(proactive) and (i + 1) % 2 == 0:
            alert = dict(proactive[alert_idx])
            alert["replay"] = True
            yield {"event": "alert.tier", "data": _dumps(alert)}
            alert_idx += 1

        if (i + 1) % max(1, kpi_every) == 0:
            kpi = alerts_svc.kpi_snapshot(ctx, date, s_int, n_open=opened)
            kpi["replay"] = True
            yield {"event": "kpi.update", "data": _dumps(kpi)}

        try:
            await asyncio.sleep(interval)
        except asyncio.CancelledError:
            break
        yield {"event": "ping", "data": "{}"}

    if not await request.is_disconnected():
        kpi = alerts_svc.kpi_snapshot(ctx, date, s_int, n_open=opened)
        kpi["replay"] = True
        kpi["done"] = True
        yield {"event": "kpi.update", "data": _dumps(kpi)}


@router.get("/stream/alerts", tags=["realtime"])
async def stream_alerts(
    request: Request,
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
    interval: float = Query(default=1.5, ge=0.1, le=10.0,
                            description="Seconds between replay ticks (accelerated)."),
    kpi_every: int = Query(default=3, ge=1, le=50,
                           description="Emit a kpi.update every N incidents."),
):
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    return EventSourceResponse(
        _event_gen(request, ctx, d, s_int, float(interval), int(kpi_every)),
        ping=15,
    )