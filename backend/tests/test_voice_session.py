"""Voice session store — serialization and restart durability."""
from __future__ import annotations

import pytest

from backend.voice import session as voice_session


@pytest.fixture(autouse=True)
def _reset():
    voice_session.clear_all()
    yield
    voice_session.clear_all()


def test_session_round_trip_serialization():
    sid = "test-session-001"
    voice_session.set_pending_confirm(
        sid,
        {"type": "approve_action", "action_id": "act-1"},
        "Approve action?",
    )
    voice_session.append_turn(sid, "user", "assign first action")
    voice_session.append_turn(sid, "assistant", "Which action?", commands=[])
    voice_session.add_decision(sid, {"type": "approve_action", "id": "act-1"})
    voice_session.set_ops_snapshot_etag(sid, "etag-abc123")

    original = voice_session.get(sid)
    assert original.pending_confirm is not None
    assert len(original.turns) == 2
    assert len(original.decisions) == 1
    assert original.ops_snapshot_etag == "etag-abc123"

    blob = voice_session._session_to_dict(original)
    restored = voice_session._session_from_dict(blob)
    assert restored.session_id == sid
    assert restored.pending_confirm == original.pending_confirm
    assert len(restored.turns) == 2
    assert restored.turns[0].text == "assign first action"
    assert restored.decisions[0]["id"] == "act-1"


class _FakeRedis:
    """Minimal in-memory redis stand-in for restart simulation."""

    def __init__(self) -> None:
        self._data: dict[bytes, bytes] = {}

    def ping(self) -> bool:
        return True

    def get(self, key: str | bytes) -> bytes | None:
        return self._data.get(key if isinstance(key, bytes) else key.encode())

    def set(self, key: str | bytes, val: bytes, ex: int | None = None) -> None:  # noqa: ARG002
        k = key if isinstance(key, bytes) else key.encode()
        self._data[k] = val

    def delete(self, *keys: str | bytes) -> None:
        for key in keys:
            k = key if isinstance(key, bytes) else key.encode()
            self._data.pop(k, None)

    def scan(self, cursor: int, match: str = "*", count: int = 100):  # noqa: ARG002
        prefix = match.replace("*", "").encode()
        keys = [k for k in self._data if k.startswith(prefix)]
        return 0, keys


def test_session_survives_simulated_restart(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(voice_session, "_redis", fake)
    monkeypatch.setattr(voice_session, "_redis_checked", True)

    sid = "restart-session"
    voice_session.set_pending_confirm(
        sid,
        {"type": "ack_incident", "incident_id": "inc-42"},
        "Ack incident?",
    )
    voice_session.append_turn(sid, "user", "ack first incident")
    voice_session.add_decision(sid, {"type": "ack_incident", "id": "inc-42"})

    voice_session._store.clear()

    loaded = voice_session.get(sid)
    assert loaded.session_id == sid
    assert loaded.pending_confirm is not None
    assert loaded.pending_confirm["cmd"]["incident_id"] == "inc-42"
    assert len(loaded.turns) == 1
    assert len(loaded.decisions) == 1


def test_clear_all_wipes_fake_redis(monkeypatch):
    fake = _FakeRedis()
    monkeypatch.setattr(voice_session, "_redis", fake)
    monkeypatch.setattr(voice_session, "_redis_checked", True)

    sid = "clear-me"
    voice_session.append_turn(sid, "user", "hello")
    assert voice_session.get(sid).turns

    voice_session.clear_all()
    assert voice_session._fetch(sid) is None
