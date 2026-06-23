"""GET /voice/context — Layer B forward-looking ops snapshot."""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Response
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.common import ShiftId
from backend.schemas.voice_turn import VoiceContextRes
from backend.services import voice_context_svc
from backend.util import BadRequest, resolve_date, shift_to_internal

router = APIRouter(prefix="/voice", tags=["voice"])


def _normalize_etag(value: str | None) -> str | None:
    if value is None:
        return None
    return value.strip().strip('"')


@router.get("/context", response_model=VoiceContextRes, tags=["voice"])
async def voice_context(
    response: Response,
    ctx: AppCtx = Depends(get_ctx),
    date: str | None = Query(default=None),
    shift: ShiftId = Query(default=ShiftId.S1),
    t: str | None = Query(
        default=None,
        description="Replay clock ISO timestamp (filters incidents, busts etag bucket).",
    ),
    if_none_match: str | None = Header(default=None, alias="If-None-Match"),
) -> VoiceContextRes | Response:
    try:
        d = resolve_date(ctx, date)
        s_int = shift_to_internal(int(shift))
    except BadRequest as e:
        raise HTTPException(status_code=422, detail=str(e))

    out = await run_in_threadpool(
        voice_context_svc.build_context, ctx, d, s_int, replay_clock_t=t,
    )
    etag = str(out["etag"])
    response.headers["ETag"] = f'"{etag}"'

    client_etag = _normalize_etag(if_none_match)
    if client_etag is not None and client_etag == etag:
        return Response(status_code=304)

    return VoiceContextRes(**out)