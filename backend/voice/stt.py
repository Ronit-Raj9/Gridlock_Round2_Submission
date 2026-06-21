"""Sarvam Saaras v3 speech-to-text adapter."""
from __future__ import annotations

import base64
import io
import logging
from typing import Any

import httpx

from backend.settings import settings
from backend.voice.audio_convert import to_wav_16k_mono

log = logging.getLogger("prahari.voice.stt")

SARVAM_STT_URL = f"{settings.sarvam_base_url.rstrip('/')}/speech-to-text"

# Map browser MIME types to Sarvam input_audio_codec values.
_MIME_TO_CODEC: dict[str, str] = {
    "audio/webm": "webm",
    "audio/ogg": "ogg",
    "audio/wav": "wav",
    "audio/x-wav": "x-wav",
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mp4": "mp4",
    "audio/m4a": "x-m4a",
    "audio/flac": "flac",
    "audio/opus": "opus",
}


class SarvamSttError(RuntimeError):
    """User-facing STT failure with a short message."""


def _guess_codec(mime: str | None, filename: str | None) -> str | None:
    if mime:
        base = mime.split(";")[0].strip().lower()
        if base in _MIME_TO_CODEC:
            return _MIME_TO_CODEC[base]
    if filename and "." in filename:
        ext = filename.rsplit(".", 1)[-1].lower()
        return _MIME_TO_CODEC.get(f"audio/{ext}", ext)
    return None


def _pick_mode(language: str, mode: str) -> str:
    """Saaras v3 modes — codemix works better for Kannada/Hindi command phrases."""
    if mode and mode != "transcribe":
        return mode
    lang = (language or "en-IN").lower()
    if lang.startswith("kn") or lang.startswith("hi"):
        return "codemix"
    return "transcribe"


def _parse_sarvam_error(resp: httpx.Response) -> str:
    try:
        body = resp.json()
        err = body.get("error") or {}
        msg = err.get("message") or body.get("detail")
        if msg:
            return str(msg)
    except Exception:  # noqa: BLE001
        pass
    if resp.status_code == 400:
        return "Sarvam could not read the audio — speak clearly and try again"
    if resp.status_code == 403:
        return "Sarvam API key rejected — check PRAHARI_SARVAM_API_KEY"
    if resp.status_code == 429:
        return "Sarvam quota exceeded — try again shortly"
    return f"Sarvam STT failed ({resp.status_code})"


def transcribe(
    audio_b64: str,
    *,
    language: str = "en-IN",
    mode: str = "transcribe",
    mime_type: str | None = None,
    filename: str | None = "recording.webm",
) -> dict[str, Any]:
    """Transcribe base64 audio via Sarvam Saaras v3. Raises on HTTP/API errors."""
    if not settings.sarvam_api_key:
        raise SarvamSttError("Sarvam API key not configured")

    try:
        raw = base64.b64decode(audio_b64, validate=True)
    except Exception as exc:  # noqa: BLE001
        raise ValueError("Invalid base64 audio payload") from exc

    wav_bytes, out_mime, out_name = to_wav_16k_mono(
        raw, mime_type=mime_type, filename=filename,
    )

    lang = (language or "en-IN").strip() or "en-IN"
    stt_mode = _pick_mode(lang, mode)

    files = {"file": (out_name, io.BytesIO(wav_bytes), out_mime)}
    data: dict[str, str] = {
        "model": settings.sarvam_stt_model,
        "mode": stt_mode,
        "language_code": lang,
    }
    codec = _guess_codec(out_mime, out_name)
    if codec:
        data["input_audio_codec"] = codec

    headers = {"api-subscription-key": settings.sarvam_api_key}

    with httpx.Client(timeout=60.0) as client:
        resp = client.post(SARVAM_STT_URL, headers=headers, data=data, files=files)
        if resp.status_code >= 400:
            detail = _parse_sarvam_error(resp)
            log.warning("Sarvam STT error %s: %s", resp.status_code, detail)
            raise SarvamSttError(detail)
        body = resp.json()

    transcript = str(body.get("transcript") or "").strip()
    if not transcript:
        raise ValueError(
            "No speech detected — hold the mic, speak a full sentence, then release"
        )

    lang_out = body.get("language_code") or lang
    confidence = body.get("language_probability")
    if confidence is None:
        confidence = 0.85

    return {
        "transcript": transcript,
        "confidence": float(confidence),
        "language": str(lang_out),
        "request_id": body.get("request_id"),
        "mode": "sarvam",
    }