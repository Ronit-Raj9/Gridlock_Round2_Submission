"""Pytest wrapper for scripts/voice_smoke.py (full smoke when app context loads)."""
from __future__ import annotations

import pytest

import backend  # noqa: F401 - path bootstrap
from backend.main import app
from scripts.voice_smoke import run_smoke


@pytest.fixture
def app_ctx_available():
    """Skip when lifespan did not load artifacts (e.g. missing ml/artifacts)."""
    try:
        with __import__("fastapi.testclient", fromlist=["TestClient"]).TestClient(app) as client:
            _ = client.app.state.appctx
    except Exception as exc:  # noqa: BLE001
        pytest.skip(f"app context unavailable: {exc}")


def test_voice_e2e_smoke(app_ctx_available, monkeypatch):
    run_smoke(monkeypatch)
