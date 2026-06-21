"""Production/finale feature tests — F23–F26, F29, F38, F40–F43.

Offline stubs with graceful fallback when env flags are OFF.
Run: ``/home/raj/anaconda3/envs/aisehack/bin/python -m pytest backend/tests/test_finale.py -v``
"""
from __future__ import annotations

import base64

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from backend.settings import settings

_FAKE_IMAGE = base64.b64encode(b"\xff\xd8\xff" + b"\x00" * 512).decode("ascii")


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


# --------------------------------------------------------------------------- #
# F24 RAG
# --------------------------------------------------------------------------- #
def test_rag_query_tanker_spill(client):
    r = client.post("/rag/query", json={"query": "protocol for tanker spill on flyover"})
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] == "keyword"
    assert len(body["citations"]) >= 1
    assert body["citations"][0]["source"]
    assert body["citations"][0]["section"]
    assert "tanker" in body["answer"].lower() or "spill" in body["answer"].lower()


def test_rag_empty_corpus_graceful(monkeypatch):
    from backend.services import rag_svc

    monkeypatch.setattr(rag_svc, "_load_chunks", lambda: [])
    out = rag_svc.query("anything")
    assert out["grounded"] is False
    assert "No SOP corpus" in out["answer"]


# --------------------------------------------------------------------------- #
# F26 Triage
# --------------------------------------------------------------------------- #
def test_triage_ambulance(client):
    r = client.post("/triage", json={
        "incident_id": "inc-2024-03-04-7",
        "description": "ambulance stuck in jam near Hebbal",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["incident_id"] == "inc-2024-03-04-7"
    assert body["priority"] == "critical"
    assert body["category"] == "Medical emergency"
    assert body["route_to"]
    assert body["suggested_actions"]
    assert body["proposal"] is True


def test_triage_default_watch(client):
    r = client.post("/triage", json={
        "incident_id": "inc-2024-03-04-3",
        "description": "minor slowdown",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["priority"] in ("watch", "warning", "critical")
    assert body["summary"]


# --------------------------------------------------------------------------- #
# F29 Green corridor
# --------------------------------------------------------------------------- #
def test_green_corridor_plan(client):
    r = client.post("/green-corridor/plan", json={
        "origin_corridor": 11,
        "dest_corridor": 7,
        "priority": "both",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["route"] == [11, 13, 7]
    assert len(body["route_names"]) == 3
    assert body["preempt"] == body["route"]
    assert body["conflict"]["detected"] is True
    assert "ambulance" in (body["conflict"].get("resolution") or "").lower()
    assert body["proposal"] is True


def test_green_corridor_vip_only(client):
    r = client.post("/green-corridor/plan", json={
        "origin_corridor": 4,
        "dest_corridor": 9,
        "priority": "vip",
    })
    assert r.status_code == 200
    body = r.json()
    assert body["conflict"]["detected"] is False
    assert body["eta_min"] > 0


# --------------------------------------------------------------------------- #
# F25 Vision
# --------------------------------------------------------------------------- #
def test_vision_verify_stub(client):
    r = client.post("/vision/verify", json={
        "image_b64": _FAKE_IMAGE,
        "claim": "accident blocking lane",
    })
    assert r.status_code == 200
    body = r.json()
    assert "verified" in body
    assert body["description"]
    assert isinstance(body["violations"], list)
    assert 0.0 <= body["confidence"] <= 1.0
    assert body["mode"] == "stub-vlm"


# --------------------------------------------------------------------------- #
# F38 Drift
# --------------------------------------------------------------------------- #
def test_drift_monitor(client):
    r = client.get("/drift")
    assert r.status_code == 200
    body = r.json()
    assert "data_drift_score" in body
    assert "prediction_drift_score" in body
    assert body["status"] in ("healthy", "retrain_recommended")
    assert len(body["features"]) >= 1
    assert "concept_drift" in body.get("notes", {})


# --------------------------------------------------------------------------- #
# F40–F43 Integrations
# --------------------------------------------------------------------------- #
def test_integrations_list(client):
    r = client.get("/integrations")
    assert r.status_code == 200
    body = r.json()
    ids = {i["id"] for i in body["integrations"]}
    assert {"astram", "mappls", "hoysala", "whatsapp"} <= ids
    hoysala = next(i for i in body["integrations"] if i["id"] == "hoysala")
    assert hoysala.get("units") and len(hoysala["units"]) >= 1


def test_integrations_astram_push_and_sync(client):
    r = client.post("/integrations/astram/push", json={"payload": {"corridor": 3, "units": 2}})
    assert r.status_code == 200
    assert r.json()["ok"] is True

    r2 = client.post("/integrations/astram/sync")
    assert r2.status_code == 200
    assert r2.json()["ok"] is True


def test_integrations_hoysala_units(client):
    r = client.get("/integrations/hoysala/units")
    assert r.status_code == 200
    body = r.json()
    assert len(body["units"]) >= 1
    assert body["units"][0]["unit_id"].startswith("HOY-")


def test_integrations_whatsapp_push(client):
    r = client.post("/integrations/whatsapp/push", json={
        "message": "Surge watch ORR East",
        "recipients": ["+919876543210"],
    })
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_integrations_mappls_config_offline(client):
    r = client.get("/integrations/mappls/config")
    assert r.status_code == 200
    body = r.json()
    assert body["mode"] in ("stub", "live")
    assert body["api_key_configured"] == bool(settings.mappls_ready)


def test_integrations_astram_status(client):
    r = client.get("/integrations/astram/status")
    assert r.status_code == 200
    body = r.json()
    assert body["connected"] is True
    assert body["mode"] == "stub"