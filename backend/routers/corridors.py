"""Corridors — static list from ``corridors.csv`` (in AppCtx)."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.data.artifacts import AppCtx
from backend.deps import get_ctx
from backend.schemas.common import Corridor

router = APIRouter(tags=["corridors"])


@router.get("/corridors", response_model=list[Corridor])
async def list_corridors(ctx: AppCtx = Depends(get_ctx)) -> list[Corridor]:
    """All monitored corridors (roads/junctions — no person fields)."""
    out: list[Corridor] = []
    df = ctx.corridors
    if df is None:
        return out
    for r in df.itertuples():
        btw = getattr(r, "betweenness", None)
        dbk = getattr(r, "dist_bottleneck_km", None)
        out.append(Corridor(
            id=int(r.corridor_id),
            name=str(r.name),
            lat=float(r.lat),
            lon=float(r.lon),
            zone=(None if getattr(r, "zone", None) is None else str(r.zone)),
            betweenness=(None if btw is None else float(btw)),
            dist_bottleneck_km=(None if dbk is None else float(dbk)),
        ))
    return out
