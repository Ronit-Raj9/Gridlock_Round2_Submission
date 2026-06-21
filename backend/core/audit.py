"""Hash-chained audit log (tamper-evident).

Every state change (publish deployment, approve/override, acknowledge incident)
appends a record:

    {seq, ts, action, payload, prev_hash, hash}

where ``hash = sha256(prev_hash + canonical(seq,ts,action,payload))``. Any edit
to a past line breaks every subsequent hash -> :func:`verify` returns False.

Storage backends (flag-gated):
  * **PostgreSQL** when ``PRAHARI_ENABLE_DB=true`` and the pool is connected.
  * **File** ``backend/runtime/audit.jsonl`` as the default + graceful fallback.

Process-local lock guards concurrent appends.
"""
from __future__ import annotations

import hashlib
import os
import threading
from datetime import datetime, timezone

import orjson

from backend.data import db as db_mod

_HERE = os.path.dirname(os.path.abspath(__file__))        # backend/core
_BACKEND = os.path.dirname(_HERE)                          # backend/
_RUNTIME = os.path.join(_BACKEND, "runtime")
LOG_PATH = os.path.join(_RUNTIME, "audit.jsonl")

GENESIS = "0" * 64  # prev_hash of the first entry

_lock = threading.Lock()


def _ensure_dir() -> None:
    os.makedirs(_RUNTIME, exist_ok=True)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _canonical(seq: int, ts: str, action: str, payload: dict) -> bytes:
    """Deterministic bytes for hashing (sorted keys, stable separators)."""
    return orjson.dumps(
        {"seq": seq, "ts": ts, "action": action, "payload": payload},
        option=orjson.OPT_SORT_KEYS,
    )


def _hash(prev_hash: str, seq: int, ts: str, action: str, payload: dict) -> str:
    h = hashlib.sha256()
    h.update(prev_hash.encode("utf-8"))
    h.update(_canonical(seq, ts, action, payload))
    return h.hexdigest()


def _read_file_lines() -> list[dict]:
    if not os.path.exists(LOG_PATH):
        return []
    out: list[dict] = []
    with open(LOG_PATH, "rb") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(orjson.loads(line))
            except orjson.JSONDecodeError:
                out.append({"_corrupt": True, "raw": line.decode("utf-8", "replace")})
    return out


def _write_file_line(record: dict) -> dict:
    _ensure_dir()
    with open(LOG_PATH, "ab") as fh:
        fh.write(orjson.dumps(record))
        fh.write(b"\n")
    return record


def _chain_tail() -> tuple[str, int]:
    """Return (prev_hash, next_seq) from the active backend."""
    if db_mod.pool_ready():
        last = db_mod.last_audit_record()
        if last is not None:
            return str(last.get("hash", GENESIS)), int(last.get("seq", 0)) + 1
        return GENESIS, 0
    existing = _read_file_lines()
    if existing:
        return str(existing[-1].get("hash", GENESIS)), len(existing)
    return GENESIS, 0


def append(entry: dict, action: str | None = None) -> dict:
    """Append one audited record. Returns the stored record (with hashes).

    ``entry`` is the payload (any JSON-serializable dict). ``action`` defaults to
    ``entry['action']`` if present, else ``"event"``. Computes ``prev_hash`` from
    the last line, ``hash`` over (prev + canonical payload), then persists.
    """
    entry = dict(entry or {})
    act = action or entry.pop("action", None) or "event"
    with _lock:
        prev_hash, seq = _chain_tail()
        ts = _now_iso()
        h = _hash(prev_hash, seq, ts, act, entry)
        record = {
            "seq": seq,
            "ts": ts,
            "action": act,
            "payload": entry,
            "prev_hash": prev_hash,
            "hash": h,
        }
        if db_mod.pool_ready() and db_mod.append_audit(record):
            return record
        return _write_file_line(record)


def read_all() -> list[dict]:
    """Return all audit records (oldest first)."""
    with _lock:
        if db_mod.pool_ready():
            rows = db_mod.read_all_audit()
            if rows is not None:
                return rows
        return _read_file_lines()


def verify() -> bool:
    """Recompute the chain; True iff every link is intact (tamper-evident)."""
    with _lock:
        if db_mod.pool_ready():
            ok = db_mod.verify_audit_chain()
            if ok is not None:
                return ok
        records = _read_file_lines()
    prev = GENESIS
    for i, rec in enumerate(records):
        if rec.get("_corrupt"):
            return False
        if rec.get("prev_hash") != prev:
            return False
        if rec.get("seq") != i:
            return False
        expect = _hash(prev, i, rec.get("ts", ""), rec.get("action", ""),
                       rec.get("payload", {}))
        if expect != rec.get("hash"):
            return False
        prev = rec["hash"]
    return True