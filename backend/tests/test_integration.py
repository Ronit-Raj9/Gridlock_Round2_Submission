"""HTTP integration contract tests — §4.1 contract table + §9 GAP-4 endpoints.

Exercises every core route via FastAPI TestClient (lifespan loads real artifacts).
Validates response shapes against Pydantic schemas. Offline: no network / LLM.

Run from ROOT:
    /home/raj/anaconda3/envs/aisehack/bin/python -m pytest backend/tests/test_integration.py -v
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from pydantic import TypeAdapter

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from backend.schemas.actions import ActionsRes
from backend.schemas.advisory import AdvisoryRes
from backend.schemas.audit import AuditRes, DeploymentRes
from backend.schemas.chat import ChatRes
from backend.schemas.anomalies import AnomaliesRes
from backend.schemas.bandobast import BandobastRes
from backend.schemas.briefing import BriefingRes
from backend.schemas.clearance import ClearanceRes
from backend.schemas.common import Corridor, OkResp
from backend.schemas.draft_order import DraftOrderRes
from backend.schemas.divert import DivertRes
from backend.schemas.forecast import ForecastRow
from backend.schemas.green_corridor import GreenCorridorRes
from backend.schemas.hawkes import HawkesRes
from backend.schemas.hotspots import HotspotsRes
from backend.schemas.incident import IncidentList
from backend.schemas.inject import InjectRes
from backend.schemas.optimize import OptimizeRes
from backend.schemas.rag import RagQueryRes
from backend.schemas.shift_plan import ShiftPlanRes
from backend.schemas.simulate import SimRes
from backend.schemas.staffing import StaffingRow
from backend.schemas.surge import SurgeRes
from backend.schemas.triage import TriageRes
from backend.schemas.validation import ValidationRes


@pytest.fixture(scope="module", autouse=True)
def offline_llm():
    """Integration tests run offline — no live LLM calls."""
    from backend.settings import settings

    prev = settings.enable_llm
    settings.enable_llm = False
    yield
    settings.enable_llm = prev


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def ctx(client):
    return client.app.state.appctx


@pytest.fixture(scope="module")
def demo_date(ctx) -> str:
    from backend.util import default_date

    d = default_date(ctx)
    assert d is not None
    return d


def _shift_params(date: str, shift: int = 2) -> dict:
    return {"date": date, "shift": shift}


# --------------------------------------------------------------------------- #
# §4.1 — read side
# --------------------------------------------------------------------------- #
def test_integration_corridors(client):
    r = client.get("/corridors")
    assert r.status_code == 200
    rows = TypeAdapter(list[Corridor]).validate_python(r.json())
    assert len(rows) == 21
    assert all(row.id >= 0 and row.name for row in rows)


def test_integration_forecast(client, demo_date):
    r = client.get("/forecast", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    rows = TypeAdapter(list[ForecastRow]).validate_python(r.json())
    assert len(rows) >= 1
    assert all(row.lambda_upper >= row.lambda_point for row in rows)


def test_integration_frames(client, demo_date):
    r = client.get("/frames", params={"date": demo_date})
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == demo_date
    assert "meta" in body and "shifts" in body
    assert isinstance(body["shifts"], dict) and len(body["shifts"]) > 0
    shift0 = next(iter(body["shifts"].values()))
    assert "p" in shift0 and len(shift0["p"]) > 0
    frame = next(iter(shift0["p"].values()))
    assert {"risk", "placement", "coverage_pct", "exp_resp_min"} <= set(frame)


def test_integration_staffing(client, demo_date):
    r = client.get("/staffing", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    rows = TypeAdapter(list[StaffingRow]).validate_python(r.json())
    assert len(rows) >= 1
    assert all(row.officers >= 1 for row in rows)


# --------------------------------------------------------------------------- #
# §4.1 — compute side
# --------------------------------------------------------------------------- #
def test_integration_optimize(client, demo_date):
    r = client.post("/optimize", json={
        "date": demo_date, "shift": 2, "p": 8, "tau": 12.0, "robust": True,
    })
    assert r.status_code == 200
    res = OptimizeRes.model_validate(r.json())
    assert res.proposal is True
    assert res.basis == "LEARNED+PRESCRIBED"
    assert sum(res.placement.values()) <= 8 + 1


def test_integration_simulate(client, demo_date):
    opt = client.post("/optimize", json={
        "date": demo_date, "shift": 2, "p": 8, "tau": 12.0, "robust": True,
    }).json()
    r = client.post("/simulate", json={
        "date": demo_date, "shift": 2, "placement": opt["placement"], "p": 8,
    })
    assert r.status_code == 200
    res = SimRes.model_validate(r.json())
    assert "no_action" in res.vs_baselines
    assert res.proposal is True


def test_integration_divert(client):
    r = client.post("/divert", json={"closed_corridor": 10})
    assert r.status_code == 200
    res = DivertRes.model_validate(r.json())
    assert res.closed_corridor == 10
    assert res.barricade.get("basis") == "IRC SP:55"
    assert res.proposal is True


def test_integration_inject_event(client, demo_date):
    r = client.post("/inject-event", json={
        "date": demo_date, "shift": 2, "corridor": 3, "p": 8, "robust": True,
    })
    assert r.status_code == 200
    res = InjectRes.model_validate(r.json())
    assert res.injected_corridor == 3
    assert res.spike_to > 0
    assert res.proposal is True


def test_integration_briefing(client, demo_date):
    r = client.get("/briefing", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    res = BriefingRes.model_validate(r.json())
    assert res.grounded is True
    assert len(res.summary_text) > 0
    assert isinstance(res.orders, list)


# --------------------------------------------------------------------------- #
# §4.1 — realtime / HITL
# --------------------------------------------------------------------------- #
def test_integration_incidents(client, demo_date):
    r = client.get("/incidents", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    res = IncidentList.model_validate(r.json())
    assert res.source == "dataset-replay"
    assert res.date == demo_date
    for inc in res.incidents:
        assert inc.tier in ("critical", "high", "watch")
        assert inc.id.startswith("inc-")


def test_integration_incidents_ack(client):
    r = client.post("/incidents/inc-test-ack/ack")
    assert r.status_code == 200
    assert OkResp.model_validate(r.json()).ok is True


def test_integration_actions(client, demo_date):
    r = client.get("/actions", params={**_shift_params(demo_date, 2), "p": 8})
    assert r.status_code == 200
    res = ActionsRes.model_validate(r.json())
    assert res.proposal is True
    assert len(res.actions) >= 1
    act = res.actions[0]
    assert 0.0 <= act.confidence <= 1.0
    assert len(act.why) == 3


def test_integration_actions_hitl(client):
    r1 = client.post("/actions/act-test-1/approve")
    assert r1.status_code == 200
    assert OkResp.model_validate(r1.json()).ok is True

    r2 = client.post("/actions/act-test-2/override", json={"reason": "crowd override"})
    assert r2.status_code == 200
    assert OkResp.model_validate(r2.json()).ok is True


def test_integration_deployments(client, demo_date):
    r = client.post("/deployments", json={
        "date": demo_date, "shift": 2, "placement": {"3": 2, "5": 1}, "note": "integration",
    })
    assert r.status_code == 200
    res = DeploymentRes.model_validate(r.json())
    assert res.status == "published"
    assert res.id.startswith("dep-")


def test_integration_chat(client, demo_date):
    r = client.post("/chat", json={
        "messages": [{"role": "user", "content": "where should I place units?"}],
        "date": demo_date,
        "shift": 2,
    })
    assert r.status_code == 200
    res = ChatRes.model_validate(r.json())
    assert res.mode == "template"
    assert len(res.text) > 0
    assert "optimize" in res.tool_runs


def test_integration_audit(client):
    r = client.get("/audit", params={"limit": 50})
    assert r.status_code == 200
    res = AuditRes.model_validate(r.json())
    assert isinstance(res.integrity, bool)
    assert res.count >= 0


def test_integration_model_card(client):
    r = client.get("/model-card")
    assert r.status_code == 200
    body = r.json()
    assert "metrics" in body and "statement" in body and "basis" in body
    assert "roads" in body["statement"]


def test_integration_stream_alerts_opens(client, demo_date):
    with client.stream("GET", "/stream/alerts", params={
        **{"interval": 0.1}, **_shift_params(demo_date, 2),
    }) as r:
        assert r.status_code == 200
        chunk = next(r.iter_text())
        assert "stream.open" in chunk or "replay" in chunk


# --------------------------------------------------------------------------- #
# §9 GAP-4 — formerly fixture-only endpoints
# --------------------------------------------------------------------------- #
def test_integration_hotspots(client, demo_date):
    r = client.get("/hotspots", params={**_shift_params(demo_date, 2), "k": 5})
    assert r.status_code == 200
    res = HotspotsRes.model_validate(r.json())
    assert res.k == 5
    assert len(res.hotspots) >= 1
    assert res.hotspots[0].rank == 1


def test_integration_anomalies(client, demo_date):
    r = client.get("/anomalies", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    res = AnomaliesRes.model_validate(r.json())
    assert res.median_lambda_upper >= 0
    for a in res.anomalies:
        assert a.severity in ("watch", "warning", "critical")


def test_integration_validation(client):
    r = client.get("/validation")
    assert r.status_code == 200
    res = ValidationRes.model_validate(r.json())
    assert "predicts roads" in res.statement
    assert res.bias_guardrail is not None
    assert res.bias_guardrail.status == "active"


def test_integration_shift_plan(client, demo_date):
    r = client.get("/shift-plan", params={"date": demo_date})
    assert r.status_code == 200
    res = ShiftPlanRes.model_validate(r.json())
    assert res.date == demo_date
    assert len(res.shifts) == 2
    assert res.proposal is True


def test_integration_bandobast(client, demo_date):
    r = client.post("/bandobast", json={
        "event_type": "rally",
        "venue_corridor": 10,
        "expected_crowd": 5000,
        "date": demo_date,
        "shift": 2,
    })
    assert r.status_code == 200
    res = BandobastRes.model_validate(r.json())
    assert res.venue_corridor == 10
    assert res.officers_needed > 0
    assert res.proposal is True


def test_integration_advisory(client, demo_date):
    r = client.post("/advisory", json={
        "closed_corridor": 10, "date": demo_date, "shift": 2,
    })
    assert r.status_code == 200
    res = AdvisoryRes.model_validate(r.json())
    assert res.closed_corridor == 10
    assert len(res.text) > 50
    assert res.social_ready is True


def test_integration_surge(client, demo_date):
    r = client.get("/surge", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    res = SurgeRes.model_validate(r.json())
    assert res.mode == "event-metadata"
    assert len(res.warnings) >= 1
    assert res.warnings[0].tier in ("watch", "warning", "critical")


def test_integration_hawkes(client, demo_date):
    r = client.get("/hawkes", params=_shift_params(demo_date, 2))
    assert r.status_code == 200
    res = HawkesRes.model_validate(r.json())
    assert res.mode == "hawkes"
    assert res.date == demo_date
    if res.flags:
        assert 0.0 <= res.flags[0].cascade_risk <= 1.0


def test_integration_clearance(client):
    r = client.get("/clearance/3", params={"cause_group": "breakdown"})
    assert r.status_code == 200
    res = ClearanceRes.model_validate(r.json())
    assert res.corridor_id == 3
    assert 15.0 <= res.predicted_clearance_min <= 180.0
    assert res.proposal is True


def test_integration_draft_order(client, demo_date):
    r = client.post("/draft-order", json={
        "date": demo_date, "shift": 2, "type": "deployment",
    })
    assert r.status_code == 200
    res = DraftOrderRes.model_validate(r.json())
    assert res.type == "deployment"
    assert "DEPLOYMENT ORDER" in res.order_text
    assert res.proposal is True


def test_integration_green_corridor(client):
    r = client.post("/green-corridor/plan", json={
        "origin_corridor": 11, "dest_corridor": 7, "priority": "both",
    })
    assert r.status_code == 200
    res = GreenCorridorRes.model_validate(r.json())
    assert res.route == [11, 13, 7]
    assert res.proposal is True


def test_integration_triage(client):
    r = client.post("/triage", json={
        "incident_id": "inc-2024-03-04-7",
        "description": "ambulance stuck in jam near Hebbal",
    })
    assert r.status_code == 200
    res = TriageRes.model_validate(r.json())
    assert res.priority == "critical"
    assert res.proposal is True


def test_integration_rag(client):
    r = client.post("/rag/query", json={"query": "protocol for tanker spill on flyover"})
    assert r.status_code == 200
    res = RagQueryRes.model_validate(r.json())
    assert res.mode == "keyword"
    assert len(res.citations) >= 1


@pytest.mark.slow
def test_integration_drift(client):
    r = client.get("/drift")
    assert r.status_code == 200
    body = r.json()
    assert "data_drift_score" in body
    assert "prediction_drift_score" in body
    assert body["status"] in ("healthy", "retrain_recommended")
    assert len(body["features"]) >= 1


def test_integration_integrations_list(client):
    r = client.get("/integrations")
    assert r.status_code == 200
    body = r.json()
    ids = {i["id"] for i in body["integrations"]}
    assert {"astram", "mappls", "hoysala", "whatsapp"} <= ids
    assert "push_queue" in body


def test_integration_integrations_subroutes(client):
    assert client.post("/integrations/astram/push", json={"payload": {"corridor": 3}}).status_code == 200
    assert client.post("/integrations/astram/sync").status_code == 200
    assert client.get("/integrations/hoysala/units").status_code == 200
    assert client.get("/integrations/mappls/config").status_code == 200
    assert client.post("/integrations/whatsapp/push", json={
        "message": "test", "recipients": ["+919876543210"],
    }).status_code == 200