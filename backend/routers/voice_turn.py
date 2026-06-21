"""POST /voice/turn — full voice orchestration loop."""
from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool

from backend.deps import get_ctx
from backend.data.artifacts import AppCtx
from backend.schemas.voice_turn import VoiceTurnReq, VoiceTurnRes
from backend.settings import settings
from backend.voice.orchestrator import run_turn
from backend.voice.stt import SarvamSttError

log = logging.getLogger("prahari.voice.turn")

router = APIRouter(prefix="/voice", tags=["voice"])


def _voice_disabled() -> None:
    if not settings.enable_voice:
        raise HTTPException(
            status_code=503,
            detail="Voice disabled — set PRAHARI_ENABLE_VOICE=true and PRAHARI_SARVAM_API_KEY",
        )
    if not settings.sarvam_api_key:
        raise HTTPException(
            status_code=503,
            detail="Sarvam API key missing — set PRAHARI_SARVAM_API_KEY or SARVAM_API_KEY",
        )


@router.post("/turn", response_model=VoiceTurnRes)
async def voice_turn(req: VoiceTurnReq, ctx: AppCtx = Depends(get_ctx)) -> VoiceTurnRes:
    _voice_disabled()
    try:
        return await run_in_threadpool(run_turn, ctx, req)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SarvamSttError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("voice turn failed")
        raise HTTPException(status_code=502, detail="Voice turn failed — try again") from exc