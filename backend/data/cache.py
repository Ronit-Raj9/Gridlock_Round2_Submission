"""Result cache.

In-process TTL dict by default (contest, fully offline). Optional Valkey/redis
path behind ``settings.enable_valkey``. Keys via :func:`cache_key` =
``sha256(name + sorted kwargs)``.

The cache stores already-serializable Python objects (dicts / lists). When the
Valkey backend is active, values are orjson-encoded on set and decoded on get.
"""
from __future__ import annotations

import hashlib
import time
from typing import Any

import orjson

from backend.settings import settings


def cache_key(name: str, **kw: Any) -> str:
    """Stable key = sha256 hex of ``name`` + sorted kwargs (orjson-normalized)."""
    payload = {"_": name, **kw}
    blob = orjson.dumps(payload, option=orjson.OPT_SORT_KEYS)
    return hashlib.sha256(blob).hexdigest()


class Cache:
    """TTL cache. In-process dict unless Valkey enabled.

    Methods
    -------
    get(key)            -> value or None (None on miss / expired)
    set(key, val, ttl)  -> store with ttl seconds (default 300)
    """

    def __init__(self) -> None:
        self._valkey = None
        self._store: dict[str, tuple[float, Any]] = {}  # key -> (expires_at, val)
        if settings.enable_valkey:
            self._connect_valkey()

    def _connect_valkey(self) -> None:
        try:
            import redis  # redis-py speaks the Valkey protocol

            self._valkey = redis.Redis.from_url(
                settings.valkey_url, decode_responses=False
            )
            self._valkey.ping()
        except Exception:  # noqa: BLE001 - degrade to in-process on any failure
            self._valkey = None

    def get(self, key: str) -> Any | None:
        if self._valkey is not None:
            raw = self._valkey.get(key)
            return orjson.loads(raw) if raw is not None else None
        item = self._store.get(key)
        if item is None:
            return None
        expires_at, val = item
        if expires_at < time.time():
            self._store.pop(key, None)
            return None
        return val

    def set(self, key: str, val: Any, ttl: int = 300) -> None:
        if self._valkey is not None:
            self._valkey.set(key, orjson.dumps(val), ex=int(ttl))
            return
        self._store[key] = (time.time() + float(ttl), val)

    def clear(self) -> None:
        if self._valkey is not None:
            try:
                self._valkey.flushdb()
            except Exception:  # noqa: BLE001
                pass
        self._store.clear()

    def close(self) -> None:
        if self._valkey is not None:
            try:
                self._valkey.close()
            except Exception:  # noqa: BLE001
                pass
            self._valkey = None
