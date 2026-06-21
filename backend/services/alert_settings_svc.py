"""In-memory alert threshold settings (contest)."""
from __future__ import annotations

from copy import deepcopy

_DEFAULTS = {
    "thresholds": {"watch": 1.5, "warning": 3.0, "critical": 6.0},
    "ack_fatigue_minutes": 15,
}

_store: dict = deepcopy(_DEFAULTS)


def get_settings() -> dict:
    return deepcopy(_store)


def update_settings(thresholds: dict | None = None, ack_fatigue_minutes: int | None = None) -> dict:
    if thresholds is not None:
        _store["thresholds"].update(thresholds)
    if ack_fatigue_minutes is not None:
        _store["ack_fatigue_minutes"] = int(ack_fatigue_minutes)
    return get_settings()