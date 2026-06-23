"""Voice session store (Layer D).

Single store mode chosen at first use:
- Valkey when ``PRAHARI_ENABLE_VALKEY=true`` and reachable at startup
- In-process dict otherwise

No silent dual-write — Valkey mode never shadows to the in-process dict.
"""
from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Literal

import orjson

from backend.settings import settings

log = logging.getLogger("prahari.voice.session")

SESSION_TTL_SEC = 2 * 3600
_KEEP_RECENT_TURNS = 4
_CHARS_PER_TOKEN = 4
_SESSION_KEY_PREFIX = "voice:session:"

StoreMode = Literal["valkey", "memory"]

_redis: Any | None = None
_redis_checked = False
_store_mode: StoreMode | None = None
_store: dict[str, VoiceSession] = {}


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


def _connect_redis() -> Any | None:
    import redis  # redis-py speaks the Valkey protocol

    client = redis.Redis.from_url(settings.valkey_url, decode_responses=False)
    client.ping()
    return client


def _resolve_store_mode() -> StoreMode:
    """Pick valkey vs in-process once; reused for the process lifetime."""
    global _redis, _redis_checked, _store_mode  # noqa: PLW0603

    # Injected client (tests) or successful prior connect always wins.
    if _redis is not None and _redis_checked:
        _store_mode = "valkey"
        return "valkey"

    if _store_mode is not None:
        return _store_mode

    _redis_checked = True
    if settings.enable_valkey:
        try:
            _redis = _connect_redis()
            _store_mode = "valkey"
            log.info("voice session store: valkey (%s)", settings.valkey_url)
        except Exception as exc:  # noqa: BLE001
            _redis = None
            _store_mode = "memory"
            log.warning(
                "PRAHARI_ENABLE_VALKEY=true but Valkey unreachable — "
                "using in-process session store: %s",
                exc,
            )
    else:
        _redis = None
        _store_mode = "memory"

    return _store_mode


def _try_reconnect_valkey() -> bool:
    """Reconnect to Valkey; fall back to in-process memory on failure."""
    global _redis, _redis_checked, _store_mode  # noqa: PLW0603

    if not settings.enable_valkey:
        return False

    _redis = None
    _redis_checked = False
    try:
        _redis = _connect_redis()
        _redis_checked = True
        _store_mode = "valkey"
        log.info("voice session store: reconnected to Valkey")
        return True
    except Exception as exc:  # noqa: BLE001
        _redis = None
        _redis_checked = True
        _store_mode = "memory"
        log.warning(
            "voice session Valkey reconnect failed — using in-process store: %s",
            exc,
        )
        return False


def _maybe_promote_to_valkey() -> None:
    """When running in memory fallback, opportunistically promote back to Valkey."""
    if _store_mode == "memory" and settings.enable_valkey:
        _try_reconnect_valkey()


def _redis_key(session_id: str) -> str:
    return f"{_SESSION_KEY_PREFIX}{session_id}"


def _session_to_dict(session: VoiceSession) -> dict[str, Any]:
    return {
        "session_id": session.session_id,
        "user_id": session.user_id,
        "date": session.date,
        "shift": session.shift,
        "turns": [
            {
                "role": t.role,
                "text": t.text,
                "commands": t.commands,
                "ts": t.ts,
            }
            for t in session.turns
        ],
        "summary": session.summary,
        "decisions": session.decisions,
        "pending_confirm": session.pending_confirm,
        "ops_snapshot_etag": session.ops_snapshot_etag,
        "last_access": session.last_access,
    }


def _session_from_dict(data: dict[str, Any]) -> VoiceSession:
    turns = [
        TurnRecord(
            role=str(t["role"]),
            text=str(t["text"]),
            commands=t.get("commands"),
            ts=float(t.get("ts") or time.time()),
        )
        for t in (data.get("turns") or [])
    ]
    return VoiceSession(
        session_id=str(data["session_id"]),
        user_id=data.get("user_id"),
        date=data.get("date"),
        shift=data.get("shift"),
        turns=turns,
        summary=str(data.get("summary") or ""),
        decisions=list(data.get("decisions") or []),
        pending_confirm=data.get("pending_confirm"),
        ops_snapshot_etag=data.get("ops_snapshot_etag"),
        last_access=float(data.get("last_access") or time.time()),
    )


def _touch(session: VoiceSession) -> None:
    session.last_access = time.time()


def _redis_set(session: VoiceSession) -> None:
    assert _redis is not None
    _redis.set(
        _redis_key(session.session_id),
        orjson.dumps(_session_to_dict(session)),
        ex=int(SESSION_TTL_SEC),
    )


def _redis_get(session_id: str) -> VoiceSession | None:
    assert _redis is not None
    raw = _redis.get(_redis_key(session_id))
    if raw is None:
        return None
    session = _session_from_dict(orjson.loads(raw))
    if session.last_access < time.time() - SESSION_TTL_SEC:
        try:
            _redis.delete(_redis_key(session_id))
        except Exception:  # noqa: BLE001
            pass
        return None
    _touch(session)
    return session


def _persist(session: VoiceSession) -> None:
    _touch(session)
    _maybe_promote_to_valkey()
    mode = _resolve_store_mode()
    if mode == "valkey":
        try:
            _redis_set(session)
            return
        except Exception as exc:
            log.warning("Valkey session persist failed: %s", exc)
            if _try_reconnect_valkey():
                try:
                    _redis_set(session)
                    return
                except Exception as retry_exc:
                    log.warning("Valkey session persist failed after reconnect: %s", retry_exc)
            _store[session.session_id] = session
            return

    _store[session.session_id] = session


def _load(session_id: str) -> VoiceSession | None:
    _maybe_promote_to_valkey()
    mode = _resolve_store_mode()
    if mode == "valkey":
        try:
            return _redis_get(session_id)
        except Exception as exc:
            log.warning("Valkey session load failed: %s", exc)
            if _try_reconnect_valkey():
                try:
                    return _redis_get(session_id)
                except Exception as retry_exc:
                    log.warning("Valkey session load failed after reconnect: %s", retry_exc)

    session = _store.get(session_id)
    if session is None:
        return None
    if session.last_access < time.time() - SESSION_TTL_SEC:
        _store.pop(session_id, None)
        return None
    _touch(session)
    return session


def _evict_stale(now: float | None = None) -> None:
    if _resolve_store_mode() != "memory":
        return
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
    session = _load(sid) if session_id else None
    if session is None:
        session = VoiceSession(
            session_id=sid,
            user_id=user_id,
            date=date,
            shift=shift,
        )
    else:
        if user_id is not None:
            session.user_id = user_id
        if date is not None:
            session.date = date
        if shift is not None:
            session.shift = shift
    _persist(session)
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
    return _load(session_id)


def append_turn(
    session_id: str,
    role: str,
    text: str,
    commands: list[dict[str, Any]] | None = None,
) -> VoiceSession:
    session = get_or_create(session_id)
    session.turns.append(TurnRecord(role=role, text=text, commands=commands))
    _persist(session)
    return session


def set_pending_confirm(
    session_id: str,
    cmd: dict[str, Any],
    prompt: str,
) -> VoiceSession:
    session = get_or_create(session_id)
    session.pending_confirm = {"cmd": cmd, "prompt": prompt}
    _persist(session)
    return session


def clear_pending_confirm(session_id: str) -> VoiceSession | None:
    session = _fetch(session_id)
    if session is None:
        return None
    session.pending_confirm = None
    _persist(session)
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
    _persist(session)
    return session


def set_ops_snapshot_etag(session_id: str, etag: str | None) -> VoiceSession:
    session = get_or_create(session_id)
    session.ops_snapshot_etag = etag
    _persist(session)
    return session


def summarize_if_needed(
    session_id: str,
    token_budget: int = 3000,
) -> VoiceSession:
    """Hierarchical compaction: keep decisions + last N turns; compress middle."""
    session = _fetch(session_id) or get_or_create(session_id)

    if _estimate_tokens(session) <= token_budget:
        _persist(session)
        return session

    if len(session.turns) <= _KEEP_RECENT_TURNS:
        _persist(session)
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
    _persist(session)
    return session


def clear_all() -> None:
    """Test helper — wipe in-process store and redis session keys."""
    global _store_mode, _redis, _redis_checked  # noqa: PLW0603

    _store.clear()
    if _store_mode == "valkey" and _redis is not None:
        try:
            cursor = 0
            while True:
                cursor, keys = _redis.scan(cursor, match=f"{_SESSION_KEY_PREFIX}*", count=100)
                if keys:
                    _redis.delete(*keys)
                if cursor == 0:
                    break
        except Exception as exc:  # noqa: BLE001
            log.warning("Valkey session clear_all failed: %s", exc)

    if not settings.enable_valkey:
        _store_mode = None
        _redis = None
        _redis_checked = False
