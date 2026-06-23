"""G1/G2/G4 voice behavior regressions — deterministic, hermetic (STT/TTS/LLM mocked)."""
from __future__ import annotations

import base64
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.ai import agent
from backend.main import app
from backend.schemas.voice_turn import (
    LiveKpisSnapshot,
    MapLayersSnapshot,
    MapSnapshot,
    SetDateCommand,
    UiSnapshot,
    VoiceTurnReq,
)
from backend.services import ml_signals_svc, ops_narrative
from backend.util import available_dates, default_date, shift_to_internal
from backend.voice import session as voice_session
from backend.voice.lang import normalize_for_intent
from backend.voice.orchestrator import run_turn
from backend.voice.slots import parse_date

_FAKE_AUDIO = base64.b64encode(b"\x00" * 2048).decode("ascii")
_ANCHOR_DATE = "2024-03-04"
_SHIFT_BASIS_DATE = "2024-03-04"
_SHIFT_BASIS_SHIFT = 0  # internal; API shift 1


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


@pytest.fixture(autouse=True)
def _reset_sessions():
    voice_session.clear_all()
    yield
    voice_session.clear_all()


@pytest.fixture
def mock_stt(monkeypatch):
    def _factory(
        transcript: str,
        *,
        intent_text: str | None = None,
        language: str = "en-IN",
    ):
        def _fake(audio_b64, **kwargs):
            return {
                "transcript": transcript,
                "intent_text": intent_text if intent_text is not None else transcript,
                "confidence": 0.93,
                "language": kwargs.get("language", language),
                "request_id": "req-test",
                "mode": "sarvam",
            }
        return _fake
    return _factory


# --- A. NEXT-SHIFT -------------------------------------------------------------

def test_next_shift_from_s1_references_s2(ctx, ui_snapshot, mock_stt, monkeypatch):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what's the forecast next shift"),
    )
    snap = ui_snapshot.model_copy(update={"shift": 1})
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=snap))
    assert res.intent == "query"
    assert "S2" in res.speak_text
    assert "Next shift" in res.speak_text
    assert snap.date in res.speak_text
    assert "S1" not in res.speak_text.split("Next shift", 1)[-1][:20]


def test_next_shift_from_s3_rolls_to_next_day_s1(ctx, mock_stt, monkeypatch):
    date = default_date(ctx)
    dates = sorted(set(available_dates(ctx)))
    idx = dates.index(date)
    if idx + 1 >= len(dates):
        pytest.skip("no next calendar day in fixture")
    next_day = dates[idx + 1]

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what's the forecast next shift"),
    )
    snap = _ui_snapshot(date, shift=3)
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=snap))
    assert res.intent == "query"
    assert "S1" in res.speak_text
    assert next_day in res.speak_text
    assert "Next shift" in res.speak_text


# --- B. WHAT-CHANGED -----------------------------------------------------------

def test_what_changed_without_prior_turn_is_honest(ctx, mock_stt, monkeypatch):
    date = default_date(ctx)
    snap = _ui_snapshot(date, live_kpis=None)
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what changed"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=snap))
    assert res.intent == "query"
    assert "don't have an earlier snapshot" in res.speak_text.lower()


def test_what_changed_with_prior_forecast_turn_gives_delta(
    ctx, ui_snapshot, mock_stt, monkeypatch,
):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what's the forecast for tonight"),
    )
    turn1 = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    sid = turn1.session_id
    assert turn1.intent == "query"

    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what changed"),
    )
    turn2 = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=ui_snapshot,
        session_id=sid,
    ))
    assert turn2.intent == "query"
    assert "What changed" in turn2.speak_text or "what changed" in turn2.speak_text.lower()
    assert any(
        token in turn2.speak_text.lower()
        for token in ("predicted", "coverage", "hotspot", "unchanged")
    )


# --- C. CONGESTION → forecast (not clarify) ------------------------------------

def test_congestion_query_returns_forecast_not_clarify(ctx, ui_snapshot, mock_stt, monkeypatch):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("how is traffic congestion"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert res.intent == "query"
    assert res.intent != "clarify"
    assert "predicted" in res.speak_text.lower() or "forecast" in res.speak_text.lower()


# --- D. OUT-OF-SCOPE refusal ---------------------------------------------------

def test_joke_query_returns_scope_refusal(ctx, ui_snapshot, mock_stt, monkeypatch):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("tell me a joke"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    assert res.intent == "query"
    assert "traffic forecasts" in res.speak_text.lower()
    assert "corridors" in res.speak_text.lower()
    assert "predicted" not in res.speak_text.lower()


# --- F. RELATIVE DATE ----------------------------------------------------------

@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("set date to tomorrow", "2024-03-05"),
        ("today", "2024-03-04"),
        ("set date to 2023-11-19", "2023-11-19"),
    ],
)
def test_parse_date_relative_and_explicit(phrase, expected):
    assert parse_date(phrase, anchor_date=_ANCHOR_DATE) == expected


def test_set_date_to_tomorrow_emits_iso_command(ctx, ui_snapshot, mock_stt, monkeypatch):
    anchor = ui_snapshot.date
    expected = (date.fromisoformat(anchor) + timedelta(days=1)).isoformat()
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("set date to tomorrow"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    set_cmds = [c for c in res.commands if c.type == "set_date"]
    assert set_cmds
    cmd = set_cmds[0]
    assert isinstance(cmd, SetDateCommand)
    assert cmd.date == expected


# --- G. SHIFT-BASIS ML ---------------------------------------------------------

def test_ml_signals_shift_basis_when_n_events_sufficient(ctx):
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    sev = ctx.severity_corridor
    scoped, basis = ml_signals_svc._filter_shift_frame(
        sev, _SHIFT_BASIS_DATE, _SHIFT_BASIS_SHIFT,
    )
    picked, row_basis = ml_signals_svc._corridor_row(
        scoped,
        ml_signals_svc._rollup_sentinel_frame(sev),
        3,
        basis=basis,
    )
    assert picked is not None
    assert int(picked["n_events"]) >= 3
    assert row_basis == "SHIFT"

    clr = ml_signals_svc._clearance_record(ctx, 3, _SHIFT_BASIS_DATE, _SHIFT_BASIS_SHIFT)
    assert clr is not None
    assert clr["basis"] == "SHIFT"

    item = ml_signals_svc._severity_item(
        picked,
        corridor_id=3,
        names=names,
        basis=row_basis,
        date=_SHIFT_BASIS_DATE,
        shift=_SHIFT_BASIS_SHIFT,
    )
    line = ops_narrative.format_severity_historical(item)
    assert "this shift" in line
    assert "historical corpus" not in line


def test_ml_signals_corpus_rollup_when_shift_row_low_n(ctx):
    names = (ctx.pc_ctx or {}).get("names", {}) or {}
    sev = ctx.severity_corridor
    scoped, basis = ml_signals_svc._filter_shift_frame(
        sev, _SHIFT_BASIS_DATE, _SHIFT_BASIS_SHIFT,
    )
    picked, row_basis = ml_signals_svc._corridor_row(
        scoped,
        ml_signals_svc._rollup_sentinel_frame(sev),
        1,
        basis=basis,
    )
    assert picked is not None
    assert row_basis == "CORPUS_ROLLUP"

    clr = ml_signals_svc._clearance_record(ctx, 1, _SHIFT_BASIS_DATE, _SHIFT_BASIS_SHIFT)
    assert clr is not None
    assert clr["basis"] == "CORPUS_ROLLUP"

    item = ml_signals_svc._severity_item(
        picked,
        corridor_id=1,
        names=names,
        basis=row_basis,
        date=_SHIFT_BASIS_DATE,
        shift=_SHIFT_BASIS_SHIFT,
    )
    line = ops_narrative.format_severity_historical(item)
    assert "historical corpus rollup" in line
    assert "this shift" not in line


# --- H. LIVE READ --------------------------------------------------------------

def test_live_read_includes_replay_kpis_hotspot_not_corpus(
    ctx, mock_stt, monkeypatch,
):
    date = default_date(ctx)
    snap = _ui_snapshot(
        date,
        replay_clock_t=f"{date}T14:30:00+05:30",
        live_kpis=LiveKpisSnapshot(
            coverage_pct=82.5,
            exp_resp_min=9.2,
            units=12,
            open_incidents=3,
        ),
    )
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("what's the situation right now"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=snap))
    assert res.intent == "read"
    speak = res.speak_text
    assert "Replay clock" in speak
    assert "82.5" in speak or "coverage" in speak.lower()
    assert "Shift forecast hotspot" in speak
    assert "historical corpus rollup" not in speak.lower()


# --- I. kn/hi E2E + lang unit --------------------------------------------------

def test_kannada_stt_routes_intent_text_to_live_read(ctx, mock_stt, monkeypatch):
    date = default_date(ctx)
    snap = _ui_snapshot(date, replay_clock_t=f"{date}T12:00:00+05:30")
    kannada_transcript = "ಈಗ ಸ್ಥಿತಿ"
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt(
            kannada_transcript,
            intent_text="situation now",
            language="kn-IN",
        ),
    )
    res = run_turn(ctx, VoiceTurnReq(
        audio_b64=_FAKE_AUDIO,
        ui_snapshot=snap,
        language="kn-IN",
    ))
    assert res.intent == "read"
    assert res.transcript == kannada_transcript
    assert "Replay clock" in res.speak_text or "Live KPIs" in res.speak_text


def test_lang_normalize_kannada_close_corridor_phrase():
    normalized = normalize_for_intent("ಕಾರಿಡಾರ್ ಮುಚ್ಚು", "kn-IN")
    assert normalized == "close corridor"


# --- J. COMPOUND utterances ----------------------------------------------------

def test_compound_show_risk_and_hide_units(ctx, ui_snapshot, mock_stt, monkeypatch):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("show the risk layer and hide units"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    layer_cmds = [c for c in res.commands if c.type == "set_layer"]
    assert len(layer_cmds) == 2
    layers = {(c.layer, c.visible) for c in layer_cmds}
    assert ("risk", True) in layers
    assert ("units", False) in layers


def test_compound_open_first_incident_and_triage(ctx, ui_snapshot, mock_stt, monkeypatch):
    monkeypatch.setattr(
        "backend.voice.orchestrator.stt_adapter.transcribe",
        mock_stt("open first incident and triage it"),
    )
    res = run_turn(ctx, VoiceTurnReq(audio_b64=_FAKE_AUDIO, ui_snapshot=ui_snapshot))
    types = [c.type for c in res.commands]
    assert "select_incident" in types
    assert "triage_incident" in types


# --- K. BARGE-IN (skipped — no frontend vitest harness) ------------------------
# Frontend has stopVoicePlayback in voice-playback.ts but package.json has no
# vitest/jest runner; barge-in abort is not unit-tested here.


# --- agent-level sanity (next-shift template path) -----------------------------

def test_agent_next_shift_template_references_target_shift(ctx, ui_snapshot):
    d = ui_snapshot.date
    s_int = shift_to_internal(int(ui_snapshot.shift))
    nd, ns = agent._next_shift_date_internal(ctx, d, s_int)
    result = agent.answer_template(
        ctx,
        [{"role": "user", "content": "next shift forecast"}],
        d,
        int(ui_snapshot.shift),
        query_slots={"horizon": "next_shift"},
    )
    assert f"S{ns + 1}" in result["text"] or "S2" in result["text"]
    assert nd in result["text"]
