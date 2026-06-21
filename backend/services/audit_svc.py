"""Audit service — thin convenience wrapper over ``core.audit`` (hash-chain).

Routers call these helpers so the action-naming + payload shape stay consistent
across deployments / approvals / acknowledgements.
"""
from __future__ import annotations

from backend.core import audit as _audit


def record(action: str, payload: dict) -> dict:
    """Append an audited record and return it (seq, ts, hashes included)."""
    return _audit.append(dict(payload or {}), action=action)


def all_entries() -> list[dict]:
    return _audit.read_all()


def integrity() -> bool:
    return _audit.verify()
