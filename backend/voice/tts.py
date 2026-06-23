"""Sarvam Bulbul v3 text-to-speech adapter."""
from __future__ import annotations

from typing import Any

from backend.settings import settings
from backend.voice.sarvam_http import SarvamTtsError, post_json

# Re-export for backward compatibility.
__all__ = ["SarvamTtsError", "synthesize"]

# Kannada field voice default per BTP use-case.
_SPEAKER_BY_LANG: dict[str, str] = {
    "kn-IN": "kavitha",
    "hi-IN": "ritu",
    "en-IN": "shubh",
    "ta-IN": "pooja",
    "te-IN": "neha",
}


def synthesize(
    text: str,
    *,
    language: str = "en-IN",
    speaker: str | None = None,
) -> dict[str, Any]:
    """Synthesize speech via Sarvam Bulbul v3.

    Returns a dict with at least ``audio_b64`` and ``audio_mime`` (WAV).
    Called from ``/voice/tts`` and ``/voice/turn`` when ``include_audio=true``.
    """
    clean = (text or "").strip()
    if not clean:
        raise ValueError("Text is required for TTS")
    if len(clean) > 2500:
        clean = clean[:2497] + "..."

    spk = (speaker or _SPEAKER_BY_LANG.get(language) or settings.sarvam_default_speaker).lower()
    payload = {
        "text": clean,
        "target_language_code": language,
        "model": settings.sarvam_tts_model,
        "speaker": spk,
        "output_audio_codec": "wav",
        "speech_sample_rate": "24000",
        "pace": 1.0,
    }

    body = post_json(
        "text-to-speech",
        payload=payload,
        error_cls=SarvamTtsError,
        kind="tts",
    )

    audios = body.get("audios") or []
    if not audios or not audios[0]:
        raise SarvamTtsError("Sarvam returned no audio")

    return {
        "audio_b64": str(audios[0]),
        "text": clean,
        "language": language,
        "speaker": spk,
        "request_id": body.get("request_id"),
        "audio_mime": "audio/wav",
        "mode": "sarvam",
    }
