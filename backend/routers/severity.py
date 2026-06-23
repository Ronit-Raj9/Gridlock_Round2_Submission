"""GET /severity (per-corridor index) + GET /severity/events (per-event 'why').

Thin reads over ``ctx.severity_corridor`` / ``ctx.severity_events`` (no recompute).
Graceful when the artifact is missing: empty list / empty events.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.severity import SeverityEvent, SeverityEventsRes, SeverityRow

router = APIRouter(tags=["severity"])


@router.get("/severity", response_model=list[SeverityRow])
def severity(ctx: AppCtx = Depends(get_ctx)) -> list[SeverityRow]:
    """Per-corridor severity summary."""
    df = ctx.severity_corridor
    if df is None or df.empty:
        return []
    out: list[SeverityRow] = []
    for r in df.to_dict("records"):
        out.append(SeverityRow(
            corridor_id=int(r["corridor_id"]),
            severity_index=float(r["severity_index"]),
            n_events=int(r["n_events"]),
            share_elevated=float(r["share_elevated"]),
            share_critical=float(r["share_critical"]),
        ))
    return out


@router.get("/severity/events", response_model=SeverityEventsRes)
def severity_events(
    corridor_id: int | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    ctx: AppCtx = Depends(get_ctx),
) -> SeverityEventsRes:
    """Per-event severity predictions + top drivers (split on '|'), worst first."""
    df = ctx.severity_events
    if df is None or df.empty:
        return SeverityEventsRes(events=[])
    if corridor_id is not None:
        df = df[df["corridor_id"] == int(corridor_id)]
    if "proba_critical" in df.columns:
        df = df.sort_values("proba_critical", ascending=False)
    df = df.head(int(limit))

    events: list[SeverityEvent] = []
    for r in df.to_dict("records"):
        raw = r.get("top_drivers")
        drivers = [d.strip() for d in str(raw).split("|") if d and str(d).strip()] if raw is not None else []
        events.append(SeverityEvent(
            event_id=int(r["event_id"]),
            corridor_id=int(r["corridor_id"]),
            pred_class=int(r["pred_class"]),
            pred_label=str(r["pred_label"]),
            proba_low=float(r["proba_low"]),
            proba_elevated=float(r["proba_elevated"]),
            proba_critical=float(r["proba_critical"]),
            top_drivers=drivers,
        ))
    return SeverityEventsRes(events=events)
