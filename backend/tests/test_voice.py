"""Voice endpoint tests (Sarvam adapters mocked)."""
from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.settings import settings

client = TestClient(app)

# Minimal valid-ish webm header bytes for payload size checks.
_FAKE_AUDIO = base64.b64encode(b"\x00" * 2048).decode("ascii")


def test_voice_status():
    r = client.get("/voice/status")
    assert r.status_code == 200
    body = r.json()
    assert "enabled" in body
    assert body["stt_model"] == "saaras:v3"
    assert body["tts_model"] == "bulbul:v3"


def test_voice_stt_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", False)
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    r = client.post("/voice/stt", json={
        "audio_b64": _FAKE_AUDIO,
        "language": "en-IN",
    })
    assert r.status_code == 503


def test_voice_tts_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", False)
    monkeypatch.setattr(settings, "sarvam_api_key", None)
    r = client.post("/voice/tts", json={
        "text": "Deploy two units to ORR East.",
        "language": "en-IN",
    })
    assert r.status_code == 503


@pytest.fixture
def voice_enabled(monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", True)
    monkeypatch.setattr(settings, "sarvam_api_key", "test-key")


def test_voice_stt_mocked(voice_enabled, monkeypatch):
    def _fake_transcribe(audio_b64, **kwargs):
        return {
            "transcript": "Deploy two units to Hebbal",
            "confidence": 0.92,
            "language": kwargs.get("language", "en-IN"),
            "request_id": "req-test",
            "mode": "sarvam",
        }

    monkeypatch.setattr("backend.routers.voice.stt_adapter.transcribe", _fake_transcribe)

    r = client.post("/voice/stt", json={
        "audio_b64": _FAKE_AUDIO,
        "language": "kn-IN",
        "mode": "codemix",
    })
    assert r.status_code == 200
    body = r.json()
    assert "Hebbal" in body["transcript"]
    assert body["mode"] == "sarvam"
    assert body["confidence"] == 0.92


def test_voice_tts_mocked(voice_enabled, monkeypatch):
    def _fake_synthesize(text, **kwargs):
        return {
            "audio_b64": base64.b64encode(b"RIFFfake").decode("ascii"),
            "text": text,
            "language": kwargs.get("language", "en-IN"),
            "speaker": "kavitha",
            "request_id": "tts-test",
            "audio_mime": "audio/wav",
            "mode": "sarvam",
        }

    monkeypatch.setattr("backend.routers.voice.tts_adapter.synthesize", _fake_synthesize)

    r = client.post("/voice/tts", json={
        "script": "assignment",
        "language": "kn-IN",
        "corridor_name": "Hebbal",
        "units": 3,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "sarvam"
    assert "audio_b64" in body
    assert "Hebbal" in body["text"] or "ನಿಯೋಜನೆ" in body["text"]


def test_voice_transcribe_alias(voice_enabled, monkeypatch):
    monkeypatch.setattr(
        "backend.routers.voice.stt_adapter.transcribe",
        lambda audio_b64, **kw: {
            "transcript": "ok",
            "confidence": 0.9,
            "language": "en-IN",
            "mode": "sarvam",
        },
    )
    r = client.post("/voice/transcribe", json={"audio_b64": _FAKE_AUDIO})
    assert r.status_code == 200
    assert r.json()["transcript"] == "ok"