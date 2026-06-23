"""Voice intent classification + orchestrator command emission."""
from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from backend.schemas.voice_turn import VoiceTurnReq, UiSnapshot, MapSnapshot, MapLayersSnapshot, LiveKpisSnapshot
from backend.util import default_date
from backend.voice import session as voice_session
from backend.voice.intent import Intent, classify
from backend.voice.orchestrator import detect_voice_intent, run_turn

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


@pytest.fixture(autouse=True)
def _reset_sessions():
    voice_session.clear_all()
    yield
    voice_session.clear_all()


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


@pytest.mark.parametrize(
    ("text", "expected", "slot_checks"),
    [
        ("set date to 2023-11-19", Intent.SET_DATE, {"date": "2023-11-19"}),
        ("switch to night shift", Intent.SET_SHIFT, {"shift": 3}),
        ("evening shift", Intent.SET_SHIFT, {"shift": 2}),
        ("morning shift", Intent.SET_SHIFT, {"shift": 1}),
        ("shift 2", Intent.SET_SHIFT, {"shift": 2}),
        ("restart replay from start", Intent.RESTART_REPLAY, {}),
        ("go to 6:45 pm", Intent.SEEK_REPLAY, {"hour": 18, "minute": 45}),
        ("scrub to 6 pm", Intent.SET_FRAME_HOUR, {"hour": 18}),
        ("scrub to 6 am", Intent.SET_FRAME_HOUR, {"hour": 6}),
        ("scrub to 12 pm", Intent.SET_FRAME_HOUR, {"hour": 12}),
        ("scrub to 12 am", Intent.SET_FRAME_HOUR, {"hour": 0}),
        ("scrub to 18", Intent.SET_FRAME_HOUR, {"hour": 18}),
        ("scrub to 6", Intent.SET_FRAME_HOUR, {"hour": 6}),
        ("select first incident", Intent.SELECT_INCIDENT, {}),
        ("open first incident", Intent.SELECT_INCIDENT, {}),
        ("show risk layer", Intent.SET_LAYER, {"layer": "risk", "layer_visible": True}),
        ("hide incidents layer", Intent.SET_LAYER, {"layer": "incidents", "layer_visible": False}),
        ("toggle risk layer", Intent.TOGGLE_LAYER, {"layer": "risk"}),
        ("open field page", Intent.NAVIGATE_PAGE, {"page": "/field"}),
        ("go to simulate", Intent.NAVIGATE_PAGE, {"page": "/simulate"}),
        ("show analytics", Intent.NAVIGATE_PAGE, {"page": "/analytics"}),
        ("open incidents", Intent.NAVIGATE_PAGE, {"page": "/incidents"}),
        ("select Silk Board corridor", Intent.SELECT_CORRIDOR, {}),
        ("fly to Silk Board", Intent.MAP_FLY_TO, {}),
        ("close Silk Board corridor", Intent.CLOSE_CORRIDOR, {}),
        ("draft advisory for Silk Board", Intent.DRAFT_ADVISORY, {}),
        ("inject concert scenario", Intent.INJECT_SCENARIO, {"scenario_kind": "concert"}),
        ("inject vip scenario", Intent.INJECT_SCENARIO, {"scenario_kind": "vip"}),
        ("inject protest scenario", Intent.INJECT_SCENARIO, {"scenario_kind": "protest"}),
        ("publish plan", Intent.PUBLISH_PLAN, {}),
        ("generate bandobast", Intent.GENERATE_BANDOBAST, {}),
        ("draft order for Silk Board", Intent.DRAFT_ORDER, {}),
        ("triage first incident", Intent.TRIAGE_INCIDENT, {}),
        ("vision verify first incident", Intent.VISION_VERIFY, {}),
        ("approve briefing", Intent.APPROVE_BRIEFING, {}),
    ],
)
def test_classify_voice_commands(text, expected, slot_checks):
    intent, slots = classify(text)
    assert intent == expected
    for key, val in slot_checks.items():
        assert getattr(slots, key) == val


@pytest.mark.parametrize(
    ("text", "expected_bucket"),
    [
        ("open incidents", "navigate"),
        ("open field page", "navigate"),
        ("toggle risk layer", "ui_control"),
        ("scrub to 6 pm", "ui_control"),
        ("publish plan", "mutate"),
    ],
)
def test_detect_voice_intent_bucket_routing(text, expected_bucket):
    assert detect_voice_intent(text) == expected_bucket


@pytest.mark.parametrize(
    ("transcript", "cmd_type", "extra"),
    [
        ("set date to 2023-11-19", "set_date", {"date": "2023-11-19"}),
        ("switch to evening shift", "set_shift", {"shift": 2}),
        ("restart replay from start", "restart_replay", {}),
        ("go to 6:45 pm", "seek_replay_t", {}),
        ("scrub to 6 pm", "set_frame_hour", {"hour": 18}),
        ("show risk layer", "set_layer", {"layer": "risk", "visible": True}),
        ("hide diversions layer", "set_layer", {"layer": "diversions", "visible": False}),
        ("toggle units layer", "toggle_layer", {"layer": "units"}),
        ("go to field page", "navigate", {"path": "/field"}),
        ("go to simulate", "navigate", {"path": "/simulate"}),
        ("show analytics", "navigate", {"path": "/analytics"}),
        ("fly to Silk Board", "map_fly_to", {}),
        ("generate bandobast", "generate_bandobast", {}),
        ("triage first incident", "triage_incident", {}),
    ],
)
def test_orchestrator_emits_command(
    ctx: AppCtx, mock_stt, monkeypatch, transcript, cmd_type, extra,
):
    date = default_date(ctx)
    ui = _ui_snapshot(date)
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt(transcript),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui))
    matching = [c for c in res.commands if c.type == cmd_type]
    assert matching, f"expected {cmd_type} in {res.commands!r}"
    cmd = matching[0]
    for key, val in extra.items():
        assert getattr(cmd, key) == val
