"""Sarvam Bulbul v3 text-to-speech adapter."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.settings import settings

log = logging.getLogger("prahari.voice.tts")

SARVAM_TTS_URL = f"{settings.sarvam_base_url.rstrip('/')}/text-to-speech"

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
    """Synthesize speech via Sarvam Bulbul v3. Returns base64 WAV audio."""
    if not settings.sarvam_api_key:
        raise RuntimeError("Sarvam API key not configured")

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
    headers = {
        "api-subscription-key": settings.sarvam_api_key,
        "Content-Type": "application/json",
    }

    with httpx.Client(timeout=60.0) as client:
        resp = client.post(SARVAM_TTS_URL, headers=headers, json=payload)
        if resp.status_code >= 400:
            log.warning("Sarvam TTS error %s: %s", resp.status_code, resp.text[:500])
            resp.raise_for_status()
        body = resp.json()

    audios = body.get("audios") or []
    if not audios or not audios[0]:
        raise RuntimeError("Sarvam returned no audio")

    return {
        "audio_b64": str(audios[0]),
        "text": clean,
        "language": language,
        "speaker": spk,
        "request_id": body.get("request_id"),
        "audio_mime": "audio/wav",
        "mode": "sarvam",
    }