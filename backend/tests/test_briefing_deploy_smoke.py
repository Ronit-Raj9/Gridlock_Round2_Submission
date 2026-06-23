"""Smoke tests for POST /briefing/approve and derived POST /deployments."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401
from backend.main import app
from backend.schemas.audit import DeploymentRes
from backend.schemas.briefing import BriefingApproveRes


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def demo_date(client):
    from backend.util import default_date

    d = default_date(client.app.state.appctx)
    assert d is not None
    return d


def test_briefing_approve(client, demo_date):
    r = client.post("/briefing/approve", json={"date": demo_date, "shift": 2})
    assert r.status_code == 200
    res = BriefingApproveRes.model_validate(r.json())
    assert res.ok is True
    assert res.status == "approved"
    assert res.id.startswith("brf-")
    assert len(res.published_at) > 0


def test_deployment_derive_placement(client, demo_date):
    r = client.post("/deployments", json={"date": demo_date, "shift": 2, "note": "voice-smoke"})
    assert r.status_code == 200
    res = DeploymentRes.model_validate(r.json())
    assert res.status == "published"
    assert res.id.startswith("dep-")
