"""Schemas for Sarvam voice endpoints."""
from __future__ import annotations

from pydantic import BaseModel, Field


class VoiceSttReq(BaseModel):
    audio_b64: str = Field(..., min_length=32, description="Base64-encoded audio blob.")
    language: str = Field(default="en-IN", description="BCP-47 code: en-IN, kn-IN, hi-IN, …")
    mode: str = Field(default="transcribe", description="Saaras mode: transcribe, codemix, translate, …")
    mime_type: str | None = Field(default="audio/webm", description="Recorded MIME type.")
    filename: str | None = Field(default="recording.webm")


class VoiceSttRes(BaseModel):
    transcript: str
    confidence: float
    language: str
    mode: str
    request_id: str | None = None


class VoiceTtsReq(BaseModel):
    text: str | None = Field(default=None, max_length=2500)
    language: str = Field(default="en-IN")
    speaker: str | None = None
    script: str | None = Field(
        default=None,
        description="Optional template key: assignment, alert — server builds safe text.",
    )
    corridor_name: str | None = None
    units: int | None = None
    tier: str | None = None


class VoiceTtsRes(BaseModel):
    audio_b64: str
    text: str
    language: str
    speaker: str | None = None
    audio_mime: str = "audio/wav"
    mode: str
    request_id: str | None = None


class VoiceStatusRes(BaseModel):
    enabled: bool
    ready: bool
    stt_model: str
    tts_model: str
    languages: list[str]


# Legacy aliases (keep router compatibility)
class VoiceTranscribeReq(VoiceSttReq):
    pass


class VoiceTranscribeRes(VoiceSttRes):
    pass


class VoiceSynthesizeReq(VoiceTtsReq):
    pass


class VoiceSynthesizeRes(VoiceTtsRes):
    pass