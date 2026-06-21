"""POST /advisory — public advisory text from diversion plan."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.advisory import AdvisoryReq, AdvisoryRes
from backend.services import divert_svc
from backend.util import resolve_date

router = APIRouter()


def _advisory(ctx: AppCtx, closed: int, order_text: str | None, date: str, shift_api: int) -> dict:
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    cname = names.get(int(closed)) or names.get(str(closed)) or f"Corridor {closed}"
    plan = divert_svc.divert(ctx, int(closed))

    primary = plan.get("primary") or []
    alt = plan.get("alt") or []
    primary_names = [names.get(c) or names.get(str(c)) or f"Corridor {c}" for c in primary[:5]]
    alt_names = [names.get(c) or names.get(str(c)) or f"Corridor {c}" for c in alt[:5]]

    stretch = plan.get("stretch_min") or {}
    extra_min = stretch.get("primary") or stretch.get("alt")
    timing = (
        f"Effective immediately through end of shift; expect +{round(float(extra_min), 0)} min "
        "travel time on diverted routes."
        if extra_min is not None else
        "Effective immediately through end of shift; follow posted detour signage."
    )

    if order_text:
        text = (
            f"PUBLIC ADVISORY — {date}\n\n"
            f"{order_text[:800]}{'…' if len(order_text) > 800 else ''}\n\n"
            "Share via @blrcitytraffic · Namma Bengaluru app"
        )
    else:
        text = (
            f"🚦 TRAFFIC ADVISORY — Bengaluru Traffic Police\n\n"
            f"{cname} (Corridor {closed}) partial closure {date}, Shift S{shift_api}.\n\n"
            f"⚠️ Avoid {cname}; use "
            f"{', '.join(alt_names[:2]) if alt_names else 'adjacent ORR segments'}.\n"
            f"{'Primary detour via ' + ' → '.join(primary_names) + '. ' if primary_names else ''}"
            f"⏱ {timing}\n"
            f"🅿️ No parking within 500 m of closure.\n\n"
            "Updates: @blrcitytraffic · Namma Bengaluru app"
        )

    return {
        "text": text,
        "closed_corridor": int(closed),
        "corridor_name": cname,
        "alternates": alt_names,
        "timings": timing,
        "social_ready": True,
        "channels": ["X", "WhatsApp", "ASTraM"],
        "hashtags": ["#BTPAdvisory", "#BengaluruTraffic"],
        "mode": "template",
        "basis": "PRESCRIBED (diversion plan)",
        "proposal": True,
    }


@router.post("/advisory", response_model=AdvisoryRes, tags=["compute"])
async def advisory(req: AdvisoryReq, ctx: AppCtx = Depends(get_ctx)) -> AdvisoryRes:
    closed = int(req.closed_corridor) if req.closed_corridor is not None else 10
    date = resolve_date(ctx, req.date)
    shift_api = int(req.shift) if req.shift is not None else 1
    out = await run_in_threadpool(_advisory, ctx, closed, req.order_text, date, shift_api)
    return AdvisoryRes(**out)