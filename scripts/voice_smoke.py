#!/usr/bin/env python3
"""Fast E2E smoke: /voice/turn + /voice/confirm with Sarvam + LLM mocked."""
from __future__ import annotations

import base64
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from backend.schemas.voice_turn import LiveKpisSnapshot, MapLayersSnapshot, MapSnapshot, UiSnapshot
from backend.settings import settings
from backend.util import default_date
from backend.voice import session as voice_session
from fastapi.testclient import TestClient

_FAKE_AUDIO = base64.b64encode(b"\x00" * 2048).decode("ascii")


def _ui_snapshot(date: str) -> UiSnapshot:
    return UiSnapshot(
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


def _mock_stt(monkeypatch, transcript: str) -> None:
    def _fake(_audio_b64, **kwargs):
        return {
            "transcript": transcript,
            "confidence": 0.93,
            "language": kwargs.get("language", "en-IN"),
            "request_id": "smoke-req",
            "mode": "sarvam",
        }

    monkeypatch.setattr("backend.voice.orchestrator.stt_adapter.transcribe", _fake)


def _mock_tts(monkeypatch) -> None:
    def _fake(text, **kwargs):
        return {
            "audio_b64": base64.b64encode(b"RIFFfake-wav").decode("ascii"),
            "text": text,
            "language": kwargs.get("language", "en-IN"),
            "audio_mime": "audio/wav",
            "mode": "sarvam",
        }

    monkeypatch.setattr("backend.voice.orchestrator.tts_adapter.synthesize", _fake)


def run_smoke(monkeypatch) -> None:
    """Run voice turn + confirm smoke checks. Raises AssertionError on failure."""
    monkeypatch.setattr(settings, "enable_voice", True)
    monkeypatch.setattr(settings, "sarvam_api_key", "smoke-test-key")
    _mock_tts(monkeypatch)
    voice_session.clear_all()

    with TestClient(app) as client:
        ctx = client.app.state.appctx
        ui = _ui_snapshot(default_date(ctx)).model_dump()

        # Navigate utterance → navigate command
        _mock_stt(monkeypatch, "Go to incidents page")
        r_nav = client.post("/voice/turn", json={"audio_b64": _FAKE_AUDIO, "ui_snapshot": ui})
        assert r_nav.status_code == 200, r_nav.text
        nav_body = r_nav.json()
        assert nav_body["intent"] == "navigate"
        assert any(c["type"] == "navigate" and c["path"] == "/incidents" for c in nav_body["commands"])

        # HITL utterance → needs_confirm + confirm_prompt
        _mock_stt(monkeypatch, "Approve top action")
        r_hitl = client.post("/voice/turn", json={"audio_b64": _FAKE_AUDIO, "ui_snapshot": ui})
        assert r_hitl.status_code == 200, r_hitl.text
        hitl = r_hitl.json()
        assert hitl["needs_confirm"] is not None
        assert hitl["needs_confirm"]["type"] == "approve_action"
        assert hitl.get("confirm_prompt")
        session_id = hitl["session_id"]

        # POST /voice/confirm clears pending
        r_confirm = client.post(
            "/voice/confirm",
            json={"session_id": session_id, "decision": "confirm"},
        )
        assert r_confirm.status_code == 200, r_confirm.text
        confirm_body = r_confirm.json()
        assert confirm_body["cleared"] is True
        assert any(
            c["type"] == "approve_action" and c.get("confirmed") is True
            for c in confirm_body["commands"]
        )

        r_empty = client.post(
            "/voice/confirm",
            json={"session_id": session_id, "decision": "confirm"},
        )
        assert r_empty.status_code == 200
        assert r_empty.json()["cleared"] is False
        assert r_empty.json()["speak_text"] == "Nothing to confirm."


def main() -> int:
    try:
        from pytest import MonkeyPatch

        mp = MonkeyPatch()
        try:
            run_smoke(mp)
            print("voice smoke: OK")
            return 0
        finally:
            mp.undo()
    except Exception as exc:  # noqa: BLE001
        print(f"voice smoke FAILED: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
