"""Voice turn orchestrator + router tests (STT/TTS mocked)."""
from __future__ import annotations

import base64
import importlib

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.data.artifacts import AppCtx
from backend.main import app
from backend.routers import voice_turn as voice_turn_router
from backend.schemas.voice_turn import (
    LiveKpisSnapshot,
    MapLayersSnapshot,
    MapSnapshot,
    UiSnapshot,
    VoiceTurnReq,
)
from backend.settings import settings
from backend.util import default_date
from backend.voice import session as voice_session
from backend.voice.orchestrator import detect_voice_intent, run_turn
from backend.voice.stt import SarvamSttError
from backend.voice.tts import SarvamTtsError

_FAKE_AUDIO = base64.b64encode(b"\x00" * 2048).decode("ascii")
_FAKE_TTS_B64 = base64.b64encode(b"RIFFfake-wav").decode("ascii")

app.include_router(voice_turn_router.router)


def _ui_snapshot(date: str, **kwargs) -> UiSnapshot:
    base = UiSnapshot(
        pathname="/",
        date=date,
        shift=1,
        map=MapSnapshot(
            lon=77.59,
            lat=12.97,
            zoom=11.0,
            frame_hour=14,
            layers=MapLayersSnapshot(),
        ),
        live_kpis=LiveKpisSnapshot(
            coverage_pct=82.5,
            exp_resp_min=9.2,
            units=12,
            open_incidents=3,
        ),
        active_incident_ids=[f"inc-{date}-0-3"],
    )
    return base.model_copy(update=kwargs)


@pytest.fixture
def voice_enabled(monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", True)
    monkeypatch.setattr(settings, "sarvam_api_key", "test-key")


@pytest.fixture
def mock_stt(monkeypatch):
    """Patch STT at orchestrator import path."""

    def _factory(transcript: str):
        def _fake(audio_b64, **kwargs):
            return {
                "transcript": transcript,
                "confidence": 0.93,
                "language": kwargs.get("language", "en-IN"),
                "request_id": "req-test",
                "mode": "sarvam",
            }
        return _fake

    return _factory


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def ctx(client) -> AppCtx:
    return client.app.state.appctx


@pytest.fixture
def ui_snapshot(ctx) -> UiSnapshot:
    return _ui_snapshot(default_date(ctx))


@pytest.fixture(autouse=True)
def _reset_sessions():
    voice_session.clear_all()
    yield
    voice_session.clear_all()


def test_read_intent_orchestrator(ctx, ui_snapshot, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("What's the situation right now?"),
    )
    req = VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot)
    res = run_turn(ctx, req)

    assert res.intent == "read"
    assert "82.5" in res.speak_text or "coverage" in res.speak_text.lower()
    assert res.commands == []
    assert res.session_id


def test_query_intent_passes_ui_snapshot(ctx, ui_snapshot, monkeypatch, mock_stt):
    captured: dict = {}

    def _fake_answer(_ctx, messages, date, shift_api, ui_snapshot=None, query_slots=None):
        captured["ui_snapshot"] = ui_snapshot
        captured["messages"] = messages
        captured["query_slots"] = query_slots
        return {"text": "Forecast hotspot Silk Board.", "sources": [], "mode": "template", "grounded": True}

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("What's the forecast for tonight?"),
    )
    monkeypatch.setattr("backend.voice.orchestrator.agent.answer", _fake_answer)

    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert res.intent == "query"
    assert captured["ui_snapshot"] is not None
    assert captured["ui_snapshot"]["date"] == ui_snapshot.date


def test_navigate_intent_orchestrator(ctx, ui_snapshot, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Open incidents"),
    )
    req = VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot)
    res = run_turn(ctx, req)

    assert res.intent == "navigate"
    assert any(c.type == "navigate" and c.path == "/incidents" for c in res.commands)
    assert any(c.type == "set_drawer" and c.mode == "incidents" for c in res.commands)


def test_confirm_flow_orchestrator(ctx, ui_snapshot, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Assign the first action"),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert turn1.intent == "mutate"
    assert turn1.needs_confirm is not None
    assert turn1.needs_confirm.type == "approve_action"
    sid = turn1.session_id

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Yes confirm"),
    )
    turn2 = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        session_id=sid,
    ))
    assert turn2.needs_confirm is None
    assert any(
        c.type == "approve_action" and c.confirmed is True
        for c in turn2.commands
    )


def test_ack_confirm_flow(ctx, ui_snapshot, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Acknowledge the first incident"),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert turn1.needs_confirm is not None
    assert turn1.needs_confirm.type == "ack_incident"
    sid = turn1.session_id

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("confirm"),
    )
    turn2 = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        session_id=sid,
    ))
    assert turn2.needs_confirm is None
    assert any(c.type == "ack_incident" for c in turn2.commands)


def test_action_override_confirm_flow(ctx, ui_snapshot, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Override the first action because units unavailable"),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert turn1.needs_confirm is not None
    assert turn1.needs_confirm.type == "action_override"

    sid = turn1.session_id
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("yes confirm"),
    )
    turn2 = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        session_id=sid,
    ))
    assert turn2.needs_confirm is None
    assert any(c.type == "action_override" and c.confirmed is True for c in turn2.commands)


def test_corridor_resolve_silk_board(ctx):
    resolve = importlib.import_module("backend.voice.resolve")
    names = (ctx.pc_ctx or {}).get("names", {}) or {}

    resolved = resolve.resolve_corridor("Silk Board", names)
    assert resolved is not None
    assert int(resolved) == 7


@pytest.mark.parametrize(
    ("transcript", "cmd_type"),
    [
        ("pause playback", "set_playing"),
        ("resume replay", "set_playing"),
        ("set speed to 4x", "set_speed"),
        ("select Silk Board corridor", "select_corridor"),
    ],
)
def test_playback_and_corridor_commands(
    ctx, ui_snapshot, monkeypatch, mock_stt, transcript, cmd_type,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt(transcript),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert any(c.type == cmd_type for c in res.commands)


def test_include_audio_returns_b64(ctx, ui_snapshot, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("What's the situation?"),
    )

    def _fake_tts(text, **kwargs):
        return {
            "audio_b64": _FAKE_TTS_B64,
            "text": text,
            "language": kwargs.get("language", "en-IN"),
            "audio_mime": "audio/wav",
            "mode": "sarvam",
        }

    monkeypatch.setattr("backend.voice.orchestrator.tts_adapter.synthesize", _fake_tts)

    res = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        include_audio=True,
    ))
    assert res.audio_b64 == _FAKE_TTS_B64
    assert res.audio_mime == "audio/wav"


def test_voice_turn_disabled_by_default(client, ui_snapshot, monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", False)
    monkeypatch.setattr(settings, "sarvam_api_key", "")
    r = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
    })
    assert r.status_code == 503
    assert r.headers.get("content-type", "").startswith("application/problem+json")


def test_voice_turn_read_http(client, ui_snapshot, voice_enabled, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Give me a status brief"),
    )
    r = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "language": "en-IN",
        "ui_snapshot": ui_snapshot.model_dump(),
    })
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "read"
    assert body["transcript"]
    assert body["speak_text"]


def test_voice_turn_navigate_http(client, ui_snapshot, voice_enabled, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Go to surge page"),
    )
    r = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
    })
    assert r.status_code == 200
    body = r.json()
    assert body["intent"] == "navigate"
    cmds = body["commands"]
    assert any(c["type"] == "navigate" and c["path"] == "/surge" for c in cmds)


def test_voice_turn_confirm_http(client, ui_snapshot, voice_enabled, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Approve top action"),
    )
    r1 = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
    })
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["needs_confirm"] is not None
    assert b1["needs_confirm"]["type"] == "approve_action"
    sid = b1["session_id"]

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("confirm"),
    )
    r2 = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
        "session_id": sid,
    })
    assert r2.status_code == 200
    b2 = r2.json()
    assert b2["needs_confirm"] is None
    assert any(
        c["type"] == "approve_action" and c.get("confirmed") is True
        for c in b2["commands"]
    )


def test_voice_turn_sarvam_stt_error_502(client, ui_snapshot, voice_enabled, monkeypatch):
    def _boom(*_a, **_kw):
        raise SarvamSttError("Sarvam STT failed (503)")

    monkeypatch.setattr("backend.voice.orchestrator.stt_adapter.transcribe", _boom)
    r = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
    })
    assert r.status_code == 502
    assert r.headers.get("content-type", "").startswith("application/problem+json")


def test_voice_turn_sarvam_tts_error_502(client, ui_snapshot, voice_enabled, monkeypatch, mock_stt):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("What's the situation?"),
    )

    def _boom(*_a, **_kw):
        raise SarvamTtsError("Sarvam TTS failed (503)")

    monkeypatch.setattr("backend.voice.orchestrator.tts_adapter.synthesize", _boom)
    r = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
        "include_audio": True,
    })
    assert r.status_code == 200
    body = r.json()
    assert body.get("audio_b64") is None
    assert body.get("speak_text")


def test_voice_turn_value_error_422(client, ui_snapshot, voice_enabled, monkeypatch):
    def _bad(*_a, **_kw):
        raise ValueError("audio payload too short")

    monkeypatch.setattr("backend.voice.orchestrator.stt_adapter.transcribe", _bad)
    r = client.post("/voice/turn", json={
        "audio_b64": _FAKE_AUDIO,
        "ui_snapshot": ui_snapshot.model_dump(),
    })
    assert r.status_code == 422
    assert r.headers.get("content-type", "").startswith("application/problem+json")
