"""In-process voice session store (Layer D).

Keeps last turns verbatim, a rolling summary, pinned decision log, and optional
pending HITL confirm state. TTL eviction after idle timeout (default 2h).
"""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from typing import Any

SESSION_TTL_SEC = 2 * 3600
_KEEP_RECENT_TURNS = 4
_CHARS_PER_TOKEN = 4


@dataclass
class TurnRecord:
    role: str
    text: str
    commands: list[dict[str, Any]] | None = None
    ts: float = field(default_factory=time.time)


@dataclass
class VoiceSession:
    session_id: str
    user_id: str | None = None
    date: str | None = None
    shift: int | None = None
    turns: list[TurnRecord] = field(default_factory=list)
    summary: str = ""
    decisions: list[dict[str, Any]] = field(default_factory=list)
    pending_confirm: dict[str, Any] | None = None
    ops_snapshot_etag: str | None = None
    last_access: float = field(default_factory=time.time)


_store: dict[str, VoiceSession] = {}


def _touch(session: VoiceSession) -> None:
    session.last_access = time.time()


def _evict_stale(now: float | None = None) -> None:
    cutoff = (now or time.time()) - SESSION_TTL_SEC
    stale = [sid for sid, s in _store.items() if s.last_access < cutoff]
    for sid in stale:
        _store.pop(sid, None)


def _estimate_tokens(session: VoiceSession) -> int:
    parts = [session.summary]
    for d in session.decisions:
        parts.append(str(d))
    for t in session.turns:
        parts.append(f"{t.role}: {t.text}")
        if t.commands:
            parts.append(str(t.commands))
    return sum(max(1, len(p) // _CHARS_PER_TOKEN) for p in parts if p)


def _compress_turns(turns: list[TurnRecord]) -> str:
    bullets: list[str] = []
    for t in turns:
        snippet = (t.text or "").strip().replace("\n", " ")
        if len(snippet) > 120:
            snippet = snippet[:117] + "…"
        bullets.append(f"• [{t.role}] {snippet}")
    return "\n".join(bullets)


def get_or_create(
    session_id: str | None = None,
    *,
    user_id: str | None = None,
    date: str | None = None,
    shift: int | None = None,
) -> VoiceSession:
    """Return existing session or create a new one."""
    _evict_stale()
    sid = session_id or uuid.uuid4().hex
    session = _store.get(sid)
    if session is None:
        session = VoiceSession(
            session_id=sid,
            user_id=user_id,
            date=date,
            shift=shift,
        )
        _store[sid] = session
    else:
        if user_id is not None:
            session.user_id = user_id
        if date is not None:
            session.date = date
        if shift is not None:
            session.shift = shift
    _touch(session)
    return session


def get(
    session_id: str,
    *,
    user_id: str | None = None,
    date: str | None = None,
    shift: int | None = None,
) -> VoiceSession:
    """Return session by id, creating an empty one if absent."""
    return get_or_create(session_id, user_id=user_id, date=date, shift=shift)


def _fetch(session_id: str) -> VoiceSession | None:
    """Internal fetch without create (None if missing or expired)."""
    _evict_stale()
    session = _store.get(session_id)
    if session is None:
        return None
    _touch(session)
    return session


def append_turn(
    session_id: str,
    role: str,
    text: str,
    commands: list[dict[str, Any]] | None = None,
) -> VoiceSession:
    session = get_or_create(session_id)
    session.turns.append(TurnRecord(role=role, text=text, commands=commands))
    _touch(session)
    return session


def set_pending_confirm(
    session_id: str,
    cmd: dict[str, Any],
    prompt: str,
) -> VoiceSession:
    session = get_or_create(session_id)
    session.pending_confirm = {"cmd": cmd, "prompt": prompt}
    _touch(session)
    return session


def clear_pending_confirm(session_id: str) -> VoiceSession | None:
    session = _fetch(session_id)
    if session is None:
        return None
    session.pending_confirm = None
    _touch(session)
    return session


def add_decision(
    session_id: str,
    decision: dict[str, Any],
) -> VoiceSession:
    """Pin an immutable decision (survives summarization)."""
    session = get_or_create(session_id)
    entry = dict(decision)
    entry.setdefault("ts", time.time())
    session.decisions.append(entry)
    _touch(session)
    return session


def set_ops_snapshot_etag(session_id: str, etag: str | None) -> VoiceSession:
    session = get_or_create(session_id)
    session.ops_snapshot_etag = etag
    _touch(session)
    return session


def summarize_if_needed(
    session_id: str,
    token_budget: int = 3000,
) -> VoiceSession:
    """Hierarchical compaction: keep decisions + last N turns; compress middle."""
    session = _fetch(session_id) or get_or_create(session_id)

    if _estimate_tokens(session) <= token_budget:
        _touch(session)
        return session

    if len(session.turns) <= _KEEP_RECENT_TURNS:
        _touch(session)
        return session

    middle = session.turns[:-_KEEP_RECENT_TURNS]
    recent = session.turns[-_KEEP_RECENT_TURNS:]
    compressed = _compress_turns(middle)
    if compressed:
        if session.summary:
            session.summary = f"{session.summary.rstrip()}\n{compressed}"
        else:
            session.summary = compressed
    session.turns = recent
    _touch(session)
    return session


def clear_all() -> None:
    """Test helper — wipe in-process store."""
    _store.clear()