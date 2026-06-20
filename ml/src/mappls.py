"""Mappls (MapMyIndia) backend: OAuth token + Distance-Matrix + Isopolygon + Routing.

Behind ``cfg.USE_MAPPLS`` (default False). Haversine is the working default in
``src.travel_time``; this module is a drop-in traffic-aware upgrade IF credentials
land. STRICT 30-MIN TIMEBOX: on any missing-credential / network / API error we
raise ``MapplsError`` and the caller falls back to haversine. Never block the build
on Mappls.

Credentials are read from environment variables (never hardcoded):
    MAPPLS_CLIENT_ID, MAPPLS_CLIENT_SECRET

Token is cached on disk (``artifacts/cache/mappls_token.json``) for 24h.
"""
from __future__ import annotations

import json
import os
import time
from typing import Sequence

import numpy as np

from src.config import PATHS

TOKEN_URL = "https://outpost.mappls.com/api/security/oauth/token"
DISTANCE_MATRIX_URL = "https://apis.mappls.com/advancedmaps/v1/{token}/distance_matrix/driving/{coords}"
ISOPOLYGON_URL = "https://apis.mappls.com/advancedmaps/v1/{token}/isochrone"
ROUTE_URL = "https://apis.mappls.com/advancedmaps/v1/{token}/route_adv/driving/{coords}"

_TOKEN_CACHE = os.path.join(PATHS["cache"], "mappls_token.json")
_TOKEN_TTL_SEC = 24 * 3600
_HTTP_TIMEOUT = 15  # seconds per request — keep the timebox tight


class MapplsError(RuntimeError):
    """Raised on any Mappls failure so the caller can fall back to haversine."""


def _requests():
    """Lazy import so the module loads even if requests is absent."""
    try:
        import requests
    except ImportError as exc:  # pragma: no cover - env always has requests
        raise MapplsError(f"requests not installed: {exc}") from exc
    return requests


def get_token(force_refresh: bool = False) -> str:
    """OAuth client_credentials token, cached on disk for 24h.

    Raises MapplsError if credentials are missing or the auth call fails.
    """
    if not force_refresh and os.path.exists(_TOKEN_CACHE):
        try:
            with open(_TOKEN_CACHE, "r", encoding="utf-8") as fh:
                cached = json.load(fh)
            if time.time() - cached.get("fetched_at", 0) < _TOKEN_TTL_SEC:
                return cached["access_token"]
        except (json.JSONDecodeError, KeyError, OSError):
            pass  # fall through to refetch

    client_id = os.environ.get("MAPPLS_CLIENT_ID")
    client_secret = os.environ.get("MAPPLS_CLIENT_SECRET")
    if not client_id or not client_secret:
        raise MapplsError(
            "MAPPLS_CLIENT_ID / MAPPLS_CLIENT_SECRET not set in environment"
        )

    requests = _requests()
    try:
        resp = requests.post(
            TOKEN_URL,
            data={
                "grant_type": "client_credentials",
                "client_id": client_id,
                "client_secret": client_secret,
            },
            timeout=_HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001 - any failure -> fallback
        raise MapplsError(f"token request failed: {exc}") from exc

    token = payload.get("access_token")
    if not token:
        raise MapplsError(f"no access_token in response: {payload}")

    os.makedirs(PATHS["cache"], exist_ok=True)
    with open(_TOKEN_CACHE, "w", encoding="utf-8") as fh:
        json.dump({"access_token": token, "fetched_at": time.time()}, fh)
    return token


def _coords_str(coords: Sequence[tuple[float, float]]) -> str:
    """Mappls expects ``lng,lat;lng,lat;...`` order."""
    return ";".join(f"{lon},{lat}" for lat, lon in coords)


def distance_matrix(coords: Sequence[tuple[float, float]], token: str | None = None) -> np.ndarray:
    """Traffic-aware NxN travel-time matrix in MINUTES between (lat, lon) points.

    Mappls Distance Matrix returns durations in seconds; we convert to minutes.
    Raises MapplsError on any failure (caller -> haversine).
    """
    n = len(coords)
    if n == 0:
        raise MapplsError("empty coords")
    if n > 100:
        raise MapplsError(f"distance_matrix cap is 100 points, got {n}")

    token = token or get_token()
    requests = _requests()
    url = DISTANCE_MATRIX_URL.format(token=token, coords=_coords_str(coords))
    try:
        resp = requests.get(url, timeout=_HTTP_TIMEOUT)
        resp.raise_for_status()
        payload = resp.json()
    except Exception as exc:  # noqa: BLE001
        raise MapplsError(f"distance_matrix request failed: {exc}") from exc

    durations = payload.get("results", {}).get("durations")
    if durations is None:
        raise MapplsError(f"no durations in response: {payload}")

    tt = np.asarray(durations, dtype=float) / 60.0  # sec -> min
    if tt.shape != (n, n):
        raise MapplsError(f"matrix shape {tt.shape} != ({n},{n})")
    np.fill_diagonal(tt, 0.0)
    return tt


def isopolygon(lat: float, lon: float, minutes: float, token: str | None = None) -> dict:
    """Drive-time isochrone polygon (GeoJSON-ish dict) for coverage rendering.

    Returns the raw Mappls payload; caller extracts the polygon. Raises MapplsError.
    """
    token = token or get_token()
    requests = _requests()
    url = ISOPOLYGON_URL.format(token=token)
    try:
        resp = requests.get(
            url,
            params={"coordinates": f"{lat},{lon}", "contours_minutes": int(minutes)},
            timeout=_HTTP_TIMEOUT,
        )
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        raise MapplsError(f"isopolygon request failed: {exc}") from exc


def route(
    src: tuple[float, float],
    dst: tuple[float, float],
    token: str | None = None,
    exclude: str | None = None,
) -> dict:
    """Driving route (for real road detours). ``exclude`` can block segments.

    Returns the raw Mappls payload (geometry + duration). Raises MapplsError.
    """
    token = token or get_token()
    requests = _requests()
    url = ROUTE_URL.format(token=token, coords=_coords_str([src, dst]))
    params = {"geometries": "geojson"}
    if exclude:
        params["exclude"] = exclude
    try:
        resp = requests.get(url, params=params, timeout=_HTTP_TIMEOUT)
        resp.raise_for_status()
        return resp.json()
    except Exception as exc:  # noqa: BLE001
        raise MapplsError(f"route request failed: {exc}") from exc
