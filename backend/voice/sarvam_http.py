"""Shared Sarvam HTTP helpers for STT/TTS adapters."""
from __future__ import annotations

import logging
from typing import Any

import httpx

from backend.settings import settings

log = logging.getLogger("prahari.voice.sarvam")

_HTTP_TIMEOUT = httpx.Timeout(60.0, connect=10.0)

_DEFAULT_400 = {
    "stt": "Sarvam could not read the audio — speak clearly and try again",
    "tts": "Sarvam could not synthesize that text — shorten or rephrase",
    "api": "Sarvam request rejected — check payload and try again",
}
_DEFAULT_FAIL = {
    "stt": "Sarvam STT failed ({status})",
    "tts": "Sarvam TTS failed ({status})",
    "api": "Sarvam API failed ({status})",
}
_TIMEOUT_MSG = {
    "stt": "Speech recognition timed out — try again",
    "tts": "Speech synthesis timed out — try again",
    "api": "Sarvam request timed out — try again",
}
_UNAVAILABLE_MSG = {
    "stt": "Speech recognition unavailable — try again shortly",
    "tts": "Speech synthesis unavailable — try again shortly",
    "api": "Sarvam unavailable — try again shortly",
}
_INVALID_JSON = {
    "stt": "Speech recognition returned an invalid response",
    "tts": "Speech synthesis returned an invalid response",
    "api": "Sarvam returned an invalid response",
}


class SarvamApiError(RuntimeError):
    """Base Sarvam API failure with a short user-facing message."""


class SarvamSttError(SarvamApiError):
    """User-facing STT failure."""


class SarvamTtsError(SarvamApiError):
    """User-facing TTS failure."""


def sarvam_url(suffix: str) -> str:
    """Build an absolute Sarvam REST URL from a path suffix."""
    base = settings.sarvam_base_url.rstrip("/")
    path = suffix.lstrip("/")
    return f"{base}/{path}"


def parse_sarvam_error(resp: httpx.Response, *, kind: str = "api") -> str:
    """Extract a short error message from a Sarvam error response."""
    k = kind if kind in _DEFAULT_400 else "api"
    try:
        body = resp.json()
        err = body.get("error") or {}
        msg = err.get("message") or body.get("detail")
        if msg:
            return str(msg)
    except Exception:  # noqa: BLE001
        pass
    if resp.status_code == 400:
        return _DEFAULT_400[k]
    if resp.status_code == 403:
        return "Sarvam API key rejected — check PRAHARI_SARVAM_API_KEY"
    if resp.status_code == 429:
        return "Sarvam quota exceeded — try again shortly"
    return _DEFAULT_FAIL[k].format(status=resp.status_code)


def _api_headers(*, json_body: bool = False, extra: dict[str, str] | None = None) -> dict[str, str]:
    headers = {"api-subscription-key": settings.sarvam_api_key or ""}
    if json_body:
        headers["Content-Type"] = "application/json"
    if extra:
        headers.update(extra)
    return headers


def _raise_http_error(
    exc: Exception,
    *,
    error_cls: type[SarvamApiError],
    kind: str,
) -> None:
    k = kind if kind in _TIMEOUT_MSG else "api"
    if isinstance(exc, httpx.TimeoutException):
        log.warning("Sarvam %s timed out", kind)
        raise error_cls(_TIMEOUT_MSG[k]) from exc
    log.warning("Sarvam %s connection error: %s", kind, exc)
    raise error_cls(_UNAVAILABLE_MSG[k]) from exc


def _parse_json_body(
    resp: httpx.Response,
    *,
    error_cls: type[SarvamApiError],
    kind: str,
) -> dict[str, Any]:
    k = kind if kind in _INVALID_JSON else "api"
    try:
        body = resp.json()
    except ValueError as exc:
        log.warning("Sarvam %s returned non-JSON body", kind)
        raise error_cls(_INVALID_JSON[k]) from exc
    if not isinstance(body, dict):
        raise error_cls(_INVALID_JSON[k])
    return body


def post_json(
    suffix: str,
    *,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
    error_cls: type[SarvamApiError] = SarvamApiError,
    kind: str = "api",
) -> dict[str, Any]:
    """POST JSON to Sarvam; raise ``error_cls`` on failure."""
    if not settings.sarvam_api_key:
        raise error_cls("Sarvam API key not configured")

    url = sarvam_url(suffix)
    hdrs = _api_headers(json_body=True, extra=headers)
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
            resp = client.post(url, headers=hdrs, json=payload)
    except httpx.HTTPError as exc:
        _raise_http_error(exc, error_cls=error_cls, kind=kind)

    if resp.status_code >= 400:
        detail = parse_sarvam_error(resp, kind=kind)
        log.warning("Sarvam %s error %s: %s", kind, resp.status_code, detail)
        raise error_cls(detail)

    return _parse_json_body(resp, error_cls=error_cls, kind=kind)


def post_multipart(
    suffix: str,
    *,
    data: dict[str, str],
    files: dict[str, tuple[str, Any, str]],
    headers: dict[str, str] | None = None,
    error_cls: type[SarvamApiError] = SarvamApiError,
    kind: str = "api",
) -> dict[str, Any]:
    """POST multipart form to Sarvam; raise ``error_cls`` on failure."""
    if not settings.sarvam_api_key:
        raise error_cls("Sarvam API key not configured")

    url = sarvam_url(suffix)
    hdrs = _api_headers(extra=headers)
    try:
        with httpx.Client(timeout=_HTTP_TIMEOUT) as client:
            resp = client.post(url, headers=hdrs, data=data, files=files)
    except httpx.HTTPError as exc:
        _raise_http_error(exc, error_cls=error_cls, kind=kind)

    if resp.status_code >= 400:
        detail = parse_sarvam_error(resp, kind=kind)
        log.warning("Sarvam %s error %s: %s", kind, resp.status_code, detail)
        raise error_cls(detail)

    return _parse_json_body(resp, error_cls=error_cls, kind=kind)
