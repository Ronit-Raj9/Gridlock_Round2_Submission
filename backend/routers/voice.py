"""Sarvam voice — Saaras STT + Bulbul TTS (I/O adapters only, HITL).

Import ``_voice_disabled`` from this module for shared voice guard checks
(e.g. ``from backend.routers.voice import _voice_disabled``).
"""
from __future__ import annotations

import logging
from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from pydantic import TypeAdapter

from backend.schemas.voice import (
    VoiceStatusRes,
    VoiceSttReq,
    VoiceSttRes,
    VoiceSynthesizeReq,
    VoiceSynthesizeRes,
    VoiceTranscribeReq,
    VoiceTranscribeRes,
    VoiceTtsReq,
    VoiceTtsRes,
)
from backend.schemas.voice_turn import VoiceCommand, VoiceConfirmReq, VoiceConfirmRes
from backend.services import audit_svc
from backend.settings import settings
from backend.voice import scripts as voice_scripts
from backend.voice import session as voice_session
from backend.voice import stt as stt_adapter
from backend.voice import tts as tts_adapter
from backend.voice.stt import SarvamSttError
from backend.voice.tts import SarvamTtsError

log = logging.getLogger("prahari.voice")

router = APIRouter(prefix="/voice", tags=["voice"])

_SUPPORTED_LANGS = [
    "en-IN", "kn-IN", "hi-IN", "ta-IN", "te-IN", "bn-IN", "mr-IN", "gu-IN", "ml-IN",
]

__all__ = ["router", "_voice_disabled"]

_voice_cmd_adapter = TypeAdapter(VoiceCommand)


def _with_confirmed(cmd: VoiceCommand) -> VoiceCommand:
    if "confirmed" in cmd.model_fields:
        return cmd.model_copy(update={"confirmed": True})
    return cmd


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


def _resolve_tts_text(req: VoiceTtsReq) -> str:
    if req.script == "assignment" and req.corridor_name:
        return voice_scripts.assignment_script(
            req.corridor_name, int(req.units or 2), req.language,
        )
    if req.script == "alert" and req.corridor_name:
        return voice_scripts.alert_script(
            req.corridor_name, req.tier or "Watch", req.language,
        )
    if req.text and req.text.strip():
        return req.text.strip()
    raise HTTPException(status_code=422, detail="Provide text or a script with corridor_name")


@router.get("/status", response_model=VoiceStatusRes)
def voice_status() -> VoiceStatusRes:
    return VoiceStatusRes(
        enabled=settings.enable_voice,
        ready=settings.voice_ready,
        stt_model=settings.sarvam_stt_model,
        tts_model=settings.sarvam_tts_model,
        languages=_SUPPORTED_LANGS,
    )


async def _stt_handler(req: VoiceSttReq) -> VoiceSttRes:
    _voice_disabled()
    try:
        out = await run_in_threadpool(
            stt_adapter.transcribe,
            req.audio_b64,
            language=req.language,
            mode=req.mode,
            mime_type=req.mime_type,
            filename=req.filename,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SarvamSttError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Sarvam STT failed")
        raise HTTPException(status_code=502, detail="Speech recognition failed — try again") from exc

    audit_svc.record("voice.stt", {
        "language": out["language"],
        "confidence": out["confidence"],
        "transcript_len": len(out["transcript"]),
        "request_id": out.get("request_id"),
        "mode": out["mode"],
    })
    return VoiceSttRes(**out)


async def _tts_handler(req: VoiceTtsReq) -> VoiceTtsRes:
    _voice_disabled()
    text = _resolve_tts_text(req)
    try:
        out = await run_in_threadpool(
            tts_adapter.synthesize,
            text,
            language=req.language,
            speaker=req.speaker,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SarvamTtsError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001
        log.exception("Sarvam TTS failed")
        raise HTTPException(status_code=502, detail="Speech synthesis failed — try again") from exc

    audit_svc.record("voice.tts", {
        "language": out["language"],
        "speaker": out.get("speaker"),
        "text_len": len(out["text"]),
        "request_id": out.get("request_id"),
        "mode": out["mode"],
        "script": req.script,
    })
    return VoiceTtsRes(**out)


@router.post("/stt", response_model=VoiceSttRes)
async def speech_to_text(req: VoiceSttReq) -> VoiceSttRes:
    return await _stt_handler(req)


@router.post("/transcribe", response_model=VoiceTranscribeRes)
async def transcribe(req: VoiceTranscribeReq) -> VoiceTranscribeRes:
    return await _stt_handler(req)


@router.post("/tts", response_model=VoiceTtsRes)
async def text_to_speech(req: VoiceTtsReq) -> VoiceTtsRes:
    return await _tts_handler(req)


@router.post("/synthesize", response_model=VoiceSynthesizeRes)
async def synthesize(req: VoiceSynthesizeReq) -> VoiceSynthesizeRes:
    return await _tts_handler(req)


@router.post("/confirm", response_model=VoiceConfirmRes)
async def voice_confirm(req: VoiceConfirmReq) -> VoiceConfirmRes:
    """Clear backend pending confirm after a UI tap (confirm or cancel)."""
    _voice_disabled()
    session = voice_session._fetch(req.session_id)
    pending = None if session is None else session.pending_confirm
    if not pending:
        return VoiceConfirmRes(
            commands=[],
            speak_text="Nothing to confirm.",
            cleared=False,
        )

    if req.decision == "cancel":
        voice_session.clear_pending_confirm(req.session_id)
        return VoiceConfirmRes(
            commands=[],
            speak_text="Cancelled.",
            cleared=True,
        )

    cmd_dict = dict(pending.get("cmd") or {})
    try:
        cmd = _voice_cmd_adapter.validate_python(cmd_dict)
    except Exception:  # noqa: BLE001 - invalid stored pending
        log.warning("invalid pending_confirm cmd for session %s", req.session_id)
        return VoiceConfirmRes(
            commands=[],
            speak_text="Pending command invalid — try again.",
            cleared=False,
        )

    voice_session.clear_pending_confirm(req.session_id)
    return VoiceConfirmRes(
        commands=[_with_confirmed(cmd)],
        speak_text="Confirmed.",
        cleared=True,
    )
