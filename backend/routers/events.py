"""Real-event feed — per-day replay of the anonymized Astram incidents.

Thin read side: everything is precomputed in :class:`backend.data.events.EventStore`
(loaded once at lifespan). No ml/ math here. Roads, not persons — the vehicle
plate never enters the store, so it cannot be served.

  GET /events/meta            -> replay index + curated best_day (demo default)
  GET /events?date=YYYY-MM-DD -> that day's events, sorted by ts_start
"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.data.artifacts import AppCtx
from backend.data.events import EventStore
from backend.deps import get_ctx
from backend.schemas.events import EventsMeta, EventsResp

router = APIRouter(tags=["events"])


def _store(ctx: AppCtx) -> EventStore:
    return getattr(ctx, "events", None) or EventStore()


@router.get("/events/meta", response_model=EventsMeta)
async def events_meta(ctx: AppCtx = Depends(get_ctx)) -> EventsMeta:
    """Replay index: every date with events, per-date counts, and ``best_day``.

    ``best_day`` (the curated demo day the frontend defaults to) = the date with
    the most events, tie-broken by most road-closures.
    """
    store = _store(ctx)
    return EventsMeta(
        best_day=store.best_day,
        dates=store.dates,
        counts_by_date=store.counts_by_date,
    )


@router.get("/events", response_model=EventsResp)
async def events_for_day(
    date: str = Query(..., description="Replay day, YYYY-MM-DD (UTC)."),
    ctx: AppCtx = Depends(get_ctx),
) -> EventsResp:
    """Real events for ``date``, sorted by ``ts_start``.

    Unknown date -> empty list (200, not 422): the frontend can scrub to any day.
    """
    store = _store(ctx)
    return EventsResp(date=date, events=store.by_date.get(date, []))
