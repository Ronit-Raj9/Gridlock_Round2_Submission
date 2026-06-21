"""Smoke + contract tests for the read side (A) against the real artifacts.

Uses FastAPI TestClient (drives lifespan, so artifacts load). Offline: no LLM /
Valkey / external feeds. Run from ROOT:

    /home/raj/anaconda3/envs/aisehack/bin/python -m pytest backend/tests -q
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.main import app


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:   # context manager => lifespan runs (artifacts load)
        yield c


@pytest.fixture(scope="module")
def ctx(client):
    return client.app.state.appctx


def _first_demo_date(ctx) -> str:
    from backend.util import default_date
    d = default_date(ctx)
    assert d is not None
    return d


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_ready(client):
    r = client.get("/ready")
    assert r.status_code == 200
    assert r.json()["ready"] is True


def test_corridors(client):
    r = client.get("/corridors")
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list) and len(data) > 0
    row = data[0]
    assert {"id", "name", "lat", "lon", "zone"} <= set(row)
    # roads-not-persons: no person/demographic fields leak through
    assert not ({"person", "name_person", "officer", "gender", "age"} & set(row))


def test_forecast_shape_and_shift_mapping(client, ctx):
    date = _first_demo_date(ctx)
    r = client.get("/forecast", params={"date": date, "shift": 1})
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list) and len(data) > 0
    row = data[0]
    assert {"corridor_id", "lambda_point", "lambda_upper", "conf"} <= set(row)
    assert row["lambda_upper"] >= row["lambda_point"]
    assert row["basis"] == "LEARNED"


def test_forecast_bad_shift_422(client, ctx):
    date = _first_demo_date(ctx)
    # FastAPI Query validation rejects 0 (ge=1) before our handler -> 422 either way
    r = client.get("/forecast", params={"date": date, "shift": 5})
    assert r.status_code == 422


def test_forecast_unknown_date_422(client):
    r = client.get("/forecast", params={"date": "1900-01-01", "shift": 1})
    assert r.status_code == 422
    body = r.json()
    assert body["status"] == 422
    assert "title" in body  # RFC-7807 shape


def test_frames_grouping(client, ctx):
    date = _first_demo_date(ctx)
    r = client.get("/frames", params={"date": date})
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == date
    assert "shifts" in body and isinstance(body["shifts"], dict)
    # at least one shift, each with a p-bucket of precomputed frames
    assert len(body["shifts"]) > 0
    any_shift = next(iter(body["shifts"].values()))
    assert "p" in any_shift and len(any_shift["p"]) > 0
    any_frame = next(iter(any_shift["p"].values()))
    assert {"risk", "placement", "coverage_pct", "exp_resp_min"} <= set(any_frame)


def test_staffing(client, ctx):
    date = _first_demo_date(ctx)
    r = client.get("/staffing", params={"date": date, "shift": 2})
    assert r.status_code == 200
    data = r.json()
    assert isinstance(data, list) and len(data) > 0
    row = data[0]
    assert {"corridor_id", "officers", "utilization", "p_wait"} <= set(row)
    assert row["officers"] >= 1
    assert 0.0 <= row["utilization"] <= 1.0
    if row["p_wait"] is not None:
        assert 0.0 <= row["p_wait"] <= 1.0
    # internal shift id surfaced (API shift 2 -> internal 1)
    assert row["shift_id"] == 1


def test_surge_endpoint(client, ctx):
    date = _first_demo_date(ctx)
    r = client.get("/surge", params={"date": date, "shift": 1})
    assert r.status_code == 200
    body = r.json()
    assert body["date"] == date
    assert body["mode"] == "event-metadata"
    assert len(body["warnings"]) >= 1
    w = body["warnings"][0]
    assert {"id", "event_name", "tier", "risk_score", "signals", "recommendation"} <= set(w)


def test_cache_key_stable():
    from backend.data.cache import cache_key
    k1 = cache_key("forecast", date="2024-03-04", shift_id=0)
    k2 = cache_key("forecast", shift_id=0, date="2024-03-04")
    assert k1 == k2  # order-independent
    assert k1 != cache_key("forecast", date="2024-03-05", shift_id=0)
