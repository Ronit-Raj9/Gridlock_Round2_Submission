"""Copilot retrieval + chat endpoint."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from backend.main import app
from backend.settings import settings


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def demo_date(client):
    from backend.util import default_date

    return default_date(client.app.state.appctx)


def test_chat_status(client):
    r = client.get("/chat/status")
    assert r.status_code == 200
    body = r.json()
    assert "enabled" in body
    assert "ready" in body
    assert "model" in body


def test_copilot_general_greeting(client, demo_date):
    r = client.post("/chat", json={
        "messages": [{"role": "user", "content": "hi"}],
        "date": demo_date,
        "shift": 2,
        "ui_snapshot": {
            "pathname": "/copilot",
            "date": demo_date,
            "shift": 2,
            "drawer": None,
            "drawer_open": False,
            "selected_corridor": None,
            "selected_incident": None,
            "map": {
                "lon": 77.59,
                "lat": 12.97,
                "zoom": 11,
                "frame_hour": 14,
                "layers": {
                    "risk": True,
                    "units": True,
                    "incidents": True,
                    "diversions": False,
                    "hoysala": False,
                },
            },
            "connection_live": True,
            "replay_clock_t": None,
            "playing": False,
            "speed": 1,
            "live_kpis": {
                "coverage_pct": 90.5,
                "exp_resp_min": 8.2,
                "units": 8,
                "open_incidents": 1,
            },
            "active_incident_ids": ["inc-1"],
        },
    })
    assert r.status_code == 200
    body = r.json()
    assert len(body["text"]) > 20
    assert "Praharī" in body["text"] or "forecast" in body["text"].lower()
    assert body.get("retrieval_hits", 0) >= 0


def test_copilot_optimize_intent(client, demo_date):
    r = client.post("/chat", json={
        "messages": [{"role": "user", "content": "where should I deploy units tonight?"}],
        "date": demo_date,
        "shift": 2,
    })
    assert r.status_code == 200
    body = r.json()
    assert "optimize" in body.get("tool_runs", [])


@pytest.fixture
def copilot_llm_mock(monkeypatch):
    monkeypatch.setattr(settings, "enable_llm", True)
    monkeypatch.setattr(settings, "openai_api_key", "test-key")

    def _fake_complete(messages, **kwargs):
        return "Mock LLM: coverage looks stable. Recommend staging at Bellary Road."

    monkeypatch.setattr("backend.ai.llm.complete", _fake_complete)
    return True


def test_copilot_llm_path(client, demo_date, copilot_llm_mock):
    r = client.post("/chat", json={
        "messages": [{"role": "user", "content": "what is the situation?"}],
        "date": demo_date,
        "shift": 2,
    })
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "llm"
    assert "Mock LLM" in body["text"]