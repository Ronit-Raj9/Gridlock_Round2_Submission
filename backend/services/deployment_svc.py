"""Deployment service — persist HITL-published placements + audit.

A deployment is the human APPLY of a proposal (optimize/inject). We append it to
``backend/runtime/deployments.jsonl`` and write an audit record (hash-chain). No
optimization here — just persistence + provenance.
"""
from __future__ import annotations

import os
import threading
import uuid
from datetime import datetime, timezone

import orjson

from backend.services import audit_svc

_HERE = os.path.dirname(os.path.abspath(__file__))     # backend/services
_BACKEND = os.path.dirname(_HERE)                       # backend/
_RUNTIME = os.path.join(_BACKEND, "runtime")
DEPLOY_PATH = os.path.join(_RUNTIME, "deployments.jsonl")

_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def publish(date: str, shift_internal: int, placement: dict,
            note: str | None = None) -> dict:
    """Persist + audit a published deployment. Returns {id, status}."""
    dep_id = "dep-" + uuid.uuid4().hex[:12]
    plc = {str(k): int(v) for k, v in (placement or {}).items()}
    record = {
        "id": dep_id,
        "ts": _now_iso(),
        "date": str(date),
        "shift": int(shift_internal),
        "placement": plc,
        "units": int(sum(plc.values())),
        "note": note,
        "status": "published",
    }
    with _lock:
        os.makedirs(_RUNTIME, exist_ok=True)
        with open(DEPLOY_PATH, "ab") as fh:
            fh.write(orjson.dumps(record))
            fh.write(b"\n")

    audit_svc.record("deployment.publish", {
        "deployment_id": dep_id,
        "date": str(date),
        "shift": int(shift_internal),
        "units": record["units"],
        "placement": plc,
        "note": note,
    })
    return {"id": dep_id, "status": "published"}


def read_all() -> list[dict]:
    if not os.path.exists(DEPLOY_PATH):
        return []
    out: list[dict] = []
    with _lock, open(DEPLOY_PATH, "rb") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    out.append(orjson.loads(line))
                except orjson.JSONDecodeError:
                    continue
    return out
