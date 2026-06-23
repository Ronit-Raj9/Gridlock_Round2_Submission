"""Briefing approval — persist HITL-approved briefings + audit."""
from __future__ import annotations

import os
import threading
import uuid
from datetime import datetime, timezone

import orjson

from backend.services import audit_svc

_HERE = os.path.dirname(os.path.abspath(__file__))
_BACKEND = os.path.dirname(_HERE)
_RUNTIME = os.path.join(_BACKEND, "runtime")
APPROVE_PATH = os.path.join(_RUNTIME, "briefing_approvals.jsonl")

_lock = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def approve(
    date: str,
    shift_internal: int,
    briefing_id: str | None = None,
) -> dict:
    """Persist + audit an approved briefing. Returns {ok, id, status, published_at}."""
    brf_id = briefing_id or ("brf-" + uuid.uuid4().hex[:12])
    published_at = _now_iso()
    record = {
        "id": brf_id,
        "ts": published_at,
        "date": str(date),
        "shift": int(shift_internal),
        "status": "approved",
    }
    with _lock:
        os.makedirs(_RUNTIME, exist_ok=True)
        with open(APPROVE_PATH, "ab") as fh:
            fh.write(orjson.dumps(record))
            fh.write(b"\n")

    audit_svc.record("briefing.approve", {
        "briefing_id": brf_id,
        "date": str(date),
        "shift": int(shift_internal),
        "published_at": published_at,
    })
    return {
        "ok": True,
        "id": brf_id,
        "status": "approved",
        "published_at": published_at,
    }


def read_all() -> list[dict]:
    if not os.path.exists(APPROVE_PATH):
        return []
    out: list[dict] = []
    with _lock, open(APPROVE_PATH, "rb") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    out.append(orjson.loads(line))
                except orjson.JSONDecodeError:
                    continue
    return out
