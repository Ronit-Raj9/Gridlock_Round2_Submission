"""Sarvam Saaras v3 speech-to-text adapter."""
from __future__ import annotations

import base64
import io
from typing import Any

from backend.settings import settings
from backend.voice.audio_convert import to_wav_16k_mono
from backend.voice.lang import normalize_for_intent
from backend.voice.sarvam_http import SarvamSttError, post_multipart

# Re-export for backward compatibility.
__all__ = ["SarvamSttError", "transcribe"]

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


def transcribe(
    audio_b64: str,
    *,
    language: str = "en-IN",
    mode: str = "transcribe",
    mime_type: str | None = None,
    filename: str | None = "recording.webm",
) -> dict[str, Any]:
    """Transcribe base64 audio via Sarvam Saaras v3. Raises on HTTP/API errors."""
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

    body = post_multipart(
        "speech-to-text",
        data=data,
        files=files,
        error_cls=SarvamSttError,
        kind="stt",
    )

    transcript = str(body.get("transcript") or "").strip()
    if not transcript:
        raise ValueError(
            "No speech detected — hold the mic, speak a full sentence, then release"
        )

    lang_out = body.get("language_code") or lang
    confidence = body.get("language_probability")
    if confidence is None:
        confidence = 0.85

    intent_text = _extract_intent_text(body, transcript, lang_out)
    if not intent_text:
        intent_text = normalize_for_intent(transcript, str(lang_out))

    return {
        "transcript": transcript,
        "intent_text": intent_text,
        "confidence": float(confidence),
        "language": str(lang_out),
        "request_id": body.get("request_id"),
        "mode": "sarvam",
    }


def _extract_intent_text(body: dict[str, Any], transcript: str, lang: str) -> str:
    """Prefer Saaras translate/transliteration fields when present."""
    for key in (
        "translated_transcript",
        "translation",
        "transcript_en",
        "english_transcript",
        "transliteration",
    ):
        val = body.get(key)
        if isinstance(val, str) and val.strip():
            return val.strip()
    # Saaras translate mode may return English in the primary transcript field.
    if str(body.get("mode") or "").lower() == "translate":
        prefix = (lang or "").lower().split("-")[0]
        if prefix in ("kn", "hi") and transcript:
            return transcript
    return ""
