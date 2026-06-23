"""Voice regressions (C4/C1/C2/C7/C8), HITL flows, /voice/confirm, canonical ML."""
from __future__ import annotations

import base64
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from backend.schemas.voice_turn import (
    LiveKpisSnapshot,
    MapLayersSnapshot,
    MapSnapshot,
    UiSnapshot,
    VoiceTurnReq,
)
from backend.services import hawkes_svc, ml_signals_svc, voice_context_svc
from backend.settings import settings
from backend.util import default_date, shift_to_internal
from backend.voice import session as voice_session
from backend.voice.orchestrator import detect_voice_intent, run_turn
from backend.voice.tts import SarvamTtsError

_FAKE_AUDIO = base64.b64encode(b"\x00" * 2048).decode("ascii")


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


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def ctx(client):
    return client.app.state.appctx


@pytest.fixture
def ui_snapshot(ctx):
    return _ui_snapshot(default_date(ctx))


@pytest.fixture
def voice_enabled(monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", True)
    monkeypatch.setattr(settings, "sarvam_api_key", "test-key")


@pytest.fixture
def mock_stt(monkeypatch):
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


@pytest.fixture(autouse=True)
def _reset_sessions():
    voice_session.clear_all()
    yield
    voice_session.clear_all()


@pytest.fixture
def memory_session_store(monkeypatch):
    """Force in-process session store (C7)."""
    monkeypatch.setattr(voice_session, "_store_mode", "memory")
    monkeypatch.setattr(voice_session, "_redis", None)
    monkeypatch.setattr(voice_session, "_redis_checked", False)
    monkeypatch.setattr(settings, "enable_valkey", False)


# --- C4 regressions ---------------------------------------------------------

def test_c4_yesterday_does_not_trigger_confirm():
    assert detect_voice_intent("what happened yesterday") != "confirm"
    assert detect_voice_intent("what happened yesterday", has_pending=True) != "confirm"


def test_c4_show_playback_does_not_match_ack():
    assert detect_voice_intent("show playback") != "mutate"


def test_c4_unrelated_query_with_pending_clarifies_not_mutate(
    ctx, ui_snapshot, mock_stt, monkeypatch,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Approve top action"),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    sid = turn1.session_id
    pending_before = voice_session.get(sid).pending_confirm
    assert pending_before is not None

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what happened yesterday"),
    )
    turn2 = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        session_id=sid,
    ))
    assert turn2.intent == "clarify"
    # F2: re-emit needs_confirm so the confirm chip survives; session pending unchanged.
    assert turn2.needs_confirm is not None
    assert turn2.needs_confirm.type == pending_before["cmd"]["type"]
    assert all(c.type == "confirm_required" for c in turn2.commands)
    pending_after = voice_session.get(sid).pending_confirm
    assert pending_after is not None
    assert pending_after["cmd"]["type"] == pending_before["cmd"]["type"]


@pytest.mark.parametrize("cancel_phrase", ["cancel", "stop", "no"])
def test_c4_cancel_clears_pending(
    ctx, ui_snapshot, mock_stt, monkeypatch, cancel_phrase,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Approve top action"),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    sid = turn1.session_id
    assert voice_session.get(sid).pending_confirm is not None

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt(cancel_phrase),
    )
    turn2 = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        session_id=sid,
    ))
    assert turn2.intent == "clarify"
    assert voice_session.get(sid).pending_confirm is None


# --- HITL flows ---------------------------------------------------------------

@pytest.mark.parametrize(
    ("transcript", "needs_type"),
    [
        ("Approve top action", "approve_action"),
        ("Acknowledge first incident", "ack_incident"),
        ("Override the first action because units unavailable", "action_override"),
        ("Close Silk Board corridor", "close_corridor"),
        ("Draft advisory for Silk Board", "draft_advisory"),
        ("Publish plan", "publish_plan"),
        ("Approve briefing", "approve_briefing"),
    ],
)
def test_hitl_emits_confirm_required(
    ctx, ui_snapshot, mock_stt, monkeypatch, transcript, needs_type,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt(transcript),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert res.intent == "mutate"
    assert res.needs_confirm is not None
    assert res.needs_confirm.type == needs_type
    assert res.confirm_prompt
    assert any(c.type == "confirm_required" for c in res.commands)
    pending = voice_session.get(res.session_id).pending_confirm
    assert pending is not None
    assert pending["cmd"]["type"] == needs_type


def test_inject_rally_without_corridor_clarifies(
    ctx, ui_snapshot, mock_stt, monkeypatch,
):
    """Inject rally with no corridor in utterance or UI selection asks which corridor."""
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Inject rally scenario"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert res.needs_confirm is None
    assert not any(c.type == "confirm_required" for c in res.commands)
    assert "Which corridor" in res.speak_text
    assert "rally" in res.speak_text.lower()


def test_inject_rally_with_selected_corridor_emits_hitl(
    ctx, ui_snapshot, mock_stt, monkeypatch,
):
    """Inject rally uses ui.selected_corridor when utterance lacks a corridor name."""
    snap = ui_snapshot.model_copy(update={"selected_corridor": 7})
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Inject rally scenario"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=snap))
    assert res.intent == "mutate"
    assert res.needs_confirm is not None
    assert res.needs_confirm.type == "inject_scenario"
    assert res.confirm_prompt
    assert any(c.type == "confirm_required" for c in res.commands)
    pending = voice_session.get(res.session_id).pending_confirm
    assert pending is not None
    assert pending["cmd"]["type"] == "inject_scenario"


@pytest.mark.parametrize(
    ("setup_transcript", "needs_type", "cmd_type"),
    [
        ("Close Silk Board corridor", "close_corridor", "close_corridor"),
        ("Publish plan", "publish_plan", "publish_plan"),
        ("Approve briefing", "approve_briefing", "approve_briefing"),
    ],
)
def test_hitl_confirm_emits_underlying_command(
    ctx, ui_snapshot, mock_stt, monkeypatch,
    setup_transcript, needs_type, cmd_type,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt(setup_transcript),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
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
    assert voice_session.get(sid).pending_confirm is None
    confirmed = [c for c in turn2.commands if c.type == cmd_type]
    assert confirmed
    assert confirmed[0].confirmed is True


# --- POST /voice/confirm ------------------------------------------------------

def test_voice_confirm_returns_confirmed_command(client, voice_enabled, memory_session_store):
    sid = "confirm-session-1"
    voice_session.set_pending_confirm(
        sid,
        {"type": "approve_action", "action_id": "act-99"},
        "Approve?",
    )
    r = client.post("/voice/confirm", json={"session_id": sid, "decision": "confirm"})
    assert r.status_code == 200
    body = r.json()
    assert body["cleared"] is True
    assert body["speak_text"] == "Confirmed."
    assert len(body["commands"]) == 1
    assert body["commands"][0]["type"] == "approve_action"
    assert body["commands"][0]["confirmed"] is True
    assert voice_session.get(sid).pending_confirm is None


def test_voice_confirm_second_call_nothing_to_confirm(client, voice_enabled, memory_session_store):
    sid = "confirm-session-2"
    voice_session.set_pending_confirm(
        sid,
        {"type": "publish_plan"},
        "Publish?",
    )
    client.post("/voice/confirm", json={"session_id": sid, "decision": "confirm"})
    r2 = client.post("/voice/confirm", json={"session_id": sid, "decision": "confirm"})
    assert r2.status_code == 200
    body = r2.json()
    assert body["commands"] == []
    assert body["speak_text"] == "Nothing to confirm."
    assert body["cleared"] is False


def test_voice_confirm_cancel_clears_pending(client, voice_enabled, memory_session_store):
    sid = "confirm-session-3"
    voice_session.set_pending_confirm(
        sid,
        {"type": "ack_incident", "incident_id": "inc-1"},
        "Ack?",
    )
    r = client.post("/voice/confirm", json={"session_id": sid, "decision": "cancel"})
    assert r.status_code == 200
    body = r.json()
    assert body["commands"] == []
    assert body["speak_text"] == "Cancelled."
    assert body["cleared"] is True
    assert voice_session.get(sid).pending_confirm is None


def test_voice_confirm_disabled_when_voice_off(client, ui_snapshot, monkeypatch):
    monkeypatch.setattr(settings, "enable_voice", False)
    monkeypatch.setattr(settings, "sarvam_api_key", "")
    r = client.post("/voice/confirm", json={"session_id": "x", "decision": "confirm"})
    assert r.status_code == 503


# --- C1 TTS-safe turn ---------------------------------------------------------

def test_c1_tts_error_preserves_commands(
    client, ui_snapshot, voice_enabled, mock_stt, monkeypatch,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("Go to incidents page"),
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
    assert any(c["type"] == "navigate" for c in body["commands"])


# --- C2 voice context cache + incident filter ---------------------------------

def _fresh_context(ctx, date: str, shift: int, replay_t: str | None):
    ctx.cache.clear()
    s_int = shift_to_internal(shift)
    return voice_context_svc.build_context(ctx, date, s_int, replay_clock_t=replay_t)


def test_c2_same_hour_different_minute_distinct_payloads(ctx):
    date = default_date(ctx)
    t_early = f"{date}T18:00:00+05:30"
    t_late = f"{date}T18:30:00+05:30"
    early = _fresh_context(ctx, date, 1, t_early)
    late = _fresh_context(ctx, date, 1, t_late)
    assert early["t"] == t_early
    assert late["t"] == t_late
    assert early["etag"] != late["etag"]


def test_c2_future_incident_excluded_by_replay_clock(ctx):
    date = default_date(ctx)
    full = _fresh_context(ctx, date, 1, None)
    all_ids = {i["id"] for i in full["unacked_incidents"]}
    if not all_ids:
        pytest.skip("no unacked incidents in fixture")
    early_clock = f"{date}T06:00:00+05:30"
    early = _fresh_context(ctx, date, 1, early_clock)
    early_ids = {i["id"] for i in early["unacked_incidents"]}
    assert len(early_ids) <= len(all_ids)


def test_c2_mixed_offset_timestamps_not_lexicographic(ctx):
    date = default_date(ctx)
    # ``before`` is 05:30 UTC; ``after`` is 12:00 UTC; clock is 11:30 UTC (+05:30).
    # Lexicographic compare would keep both (T11/T12 < T17); aware datetime excludes ``after``.
    incidents = [
        {"id": "before", "ts": f"{date}T11:00:00+05:30", "tier": "watch"},
        {"id": "after", "ts": f"{date}T12:00:00Z", "tier": "watch"},
    ]
    clock = f"{date}T17:00:00+05:30"
    filtered = voice_context_svc._incidents_as_of(incidents, clock)
    ids = {i["id"] for i in filtered}
    assert "before" in ids
    assert "after" not in ids


# --- C7 session pending round-trip --------------------------------------------

def test_c7_pending_confirm_round_trip_memory(memory_session_store):
    sid = "mem-pending-1"
    voice_session.set_pending_confirm(
        sid,
        {"type": "close_corridor", "corridor_id": 7},
        "Close corridor?",
    )
    loaded = voice_session.get(sid)
    assert loaded.pending_confirm is not None
    assert loaded.pending_confirm["cmd"]["corridor_id"] == 7

    voice_session.clear_pending_confirm(sid)
    assert voice_session.get(sid).pending_confirm is None


def test_c7_clear_all_resets_memory_store(memory_session_store):
    sid = "mem-clear-1"
    voice_session.set_pending_confirm(sid, {"type": "publish_plan"}, "Publish?")
    voice_session.append_turn(sid, "user", "hello")
    voice_session.clear_all()
    assert voice_session._fetch(sid) is None


# --- C8 data_as_of clamping ---------------------------------------------------

def test_c8_data_as_of_not_in_future(ctx):
    date = default_date(ctx)
    ctx.cache.clear()
    payload = voice_context_svc.build_context(ctx, date, shift_to_internal(1))
    data_as_of = datetime.fromisoformat(payload["data_as_of"].replace("Z", "+00:00"))
    loaded_at = ctx.loaded_at
    if loaded_at.tzinfo is None:
        loaded_at = loaded_at.replace(tzinfo=timezone.utc)
    assert data_as_of <= loaded_at


def test_c8_data_as_of_reflects_layer_b_artifacts(ctx, monkeypatch):
    from src.config import PATHS

    date = default_date(ctx)
    ctx.cache.clear()
    fake_mtime = ctx.loaded_at.timestamp() - 3600
    real_getmtime = __import__("os").path.getmtime

    def _patched_getmtime(path):
        key = next((k for k, p in PATHS.items() if p == path), None)
        if key in voice_context_svc._LAYER_B_ARTIFACT_KEYS:
            return fake_mtime
        return real_getmtime(path)

    monkeypatch.setattr("os.path.getmtime", _patched_getmtime)
    payload = voice_context_svc.build_context(ctx, date, shift_to_internal(1))
    expected = datetime.fromtimestamp(fake_mtime, tz=timezone.utc).isoformat()
    assert payload["data_as_of"] == expected


# --- Canonical hawkes + clearance ---------------------------------------------

def test_canonical_hawkes_matches_router(ctx, client):
    date = default_date(ctx)
    s_int = shift_to_internal(1)
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    svc_flags = hawkes_svc.enriched_flags(ctx, date, s_int, names)
    r = client.get("/hawkes", params={"date": date, "shift": 1})
    assert r.status_code == 200
    router_flags = r.json()["flags"]
    assert len(svc_flags) == len(router_flags)
    for svc_row, router_row in zip(svc_flags, router_flags, strict=True):
        assert svc_row["corridor_id"] == router_row["corridor_id"]
        assert svc_row["cascade_risk"] == router_row["cascade_risk"]
        assert svc_row["flag"] == router_row["flag"]


def test_canonical_clearance_for_known_corridor(ctx):
    val = ml_signals_svc.clearance_for_corridor(ctx, 7)
    assert val is not None
    assert isinstance(val, float)
    assert 0 < val < 120
