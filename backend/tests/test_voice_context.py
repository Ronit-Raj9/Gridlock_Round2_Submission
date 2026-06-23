"""Layer B voice context — shape, etag stability, and 304 caching."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from backend.routers import voice_context as voice_context_router
from backend.schemas.voice_turn import VoiceContextRes
from backend.util import default_date


app.include_router(voice_context_router.router)


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="module")
def ctx(client):
    return client.app.state.appctx


def _demo_date(ctx) -> str:
    d = default_date(ctx)
    assert d is not None
    return d


def test_voice_context_shape(client, ctx):
    date = _demo_date(ctx)
    r = client.get("/voice/context", params={"date": date, "shift": 1})
    assert r.status_code == 200

    body = VoiceContextRes.model_validate(r.json())
    assert body.etag
    assert len(body.etag) == 16
    assert body.as_of
    assert isinstance(body.forecast_top, list)
    assert isinstance(body.top_actions, list)
    assert isinstance(body.unacked_incidents, list)
    assert isinstance(body.severity_top, list)
    assert isinstance(body.clearance_hints, list)
    assert isinstance(body.hawkes_flags, list)
    assert isinstance(body.diversion_ready, list)
    assert body.data_as_of

    if body.forecast_top:
        row = body.forecast_top[0]
        assert row.corridor_id >= 0
        assert row.corridor_name
        assert row.predicted >= 0

    if body.top_actions:
        action = body.top_actions[0]
        assert action.id
        assert action.rank >= 1
        assert 0.0 <= action.confidence <= 1.0

    if body.unacked_incidents:
        inc = body.unacked_incidents[0]
        assert inc.id
        assert inc.tier
        assert inc.ts

    assert "ETag" in r.headers
    assert r.headers["ETag"].strip('"') == body.etag


def test_voice_context_replay_clock_t_param(client, ctx):
    date = _demo_date(ctx)
    clock = "2023-11-19T18:00:00+05:30"
    r = client.get(
        "/voice/context",
        params={"date": date, "shift": 1, "t": clock},
    )
    assert r.status_code == 200
    body = VoiceContextRes.model_validate(r.json())
    assert body.t == clock


def test_voice_context_etag_stable(client, ctx):
    date = _demo_date(ctx)
    params = {"date": date, "shift": 2}

    r1 = client.get("/voice/context", params=params)
    r2 = client.get("/voice/context", params=params)
    assert r1.status_code == 200
    assert r2.status_code == 200

    etag1 = r1.json()["etag"]
    etag2 = r2.json()["etag"]
    assert etag1 == etag2
    assert len(etag1) == 16


def test_voice_context_if_none_match_304(client, ctx):
    date = _demo_date(ctx)
    params = {"date": date, "shift": 1}

    first = client.get("/voice/context", params=params)
    assert first.status_code == 200
    etag = first.json()["etag"]

    second = client.get(
        "/voice/context",
        params=params,
        headers={"If-None-Match": f'"{etag}"'},
    )
    assert second.status_code == 304
    assert second.content == b""