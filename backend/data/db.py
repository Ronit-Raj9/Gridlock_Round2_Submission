"""Optional PostgreSQL layer (``PRAHARI_ENABLE_DB=true``).

Provides an asyncpg connection pool and audit persistence. When the flag is OFF
or the database is unreachable, every call degrades gracefully — contest/offline
mode keeps using the file-backed audit in ``backend/core/audit.py``.
"""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import orjson

from backend.settings import Settings, settings

log = logging.getLogger("prahari.db")

_pool: Any | None = None
_loop: asyncio.AbstractEventLoop | None = None
_ready: bool = False


def pool_ready() -> bool:
    """True when DB flag is on and the asyncpg pool is connected."""
    return _ready and _pool is not None


async def init(settings_obj: Settings | None = None) -> None:
    """Create the asyncpg pool when ``enable_db`` is set. Never raises."""
    global _pool, _loop, _ready

    cfg = settings_obj or settings
    _loop = asyncio.get_running_loop()
    _ready = False
    _pool = None

    if not cfg.db_ready:
        log.info("db disabled (PRAHARI_ENABLE_DB=false or no DATABASE_URL)")
        return

    try:
        import asyncpg  # optional — only needed when DB flag is on

        dsn = cfg.database_url.replace("postgresql://", "postgres://", 1)
        _pool = await asyncpg.create_pool(
            dsn,
            min_size=cfg.db_min_pool,
            max_size=cfg.db_max_pool,
            command_timeout=30,
        )
        async with _pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        _ready = True
        log.info("asyncpg pool ready")
    except Exception as exc:  # noqa: BLE001 — degrade to file audit
        log.warning("db pool unavailable, falling back to file audit: %s", exc)
        if _pool is not None:
            try:
                await _pool.close()
            except Exception:  # noqa: BLE001
                pass
        _pool = None
        _ready = False


async def close() -> None:
    """Close the pool on shutdown."""
    global _pool, _ready
    if _pool is not None:
        try:
            await _pool.close()
        except Exception as exc:  # noqa: BLE001
            log.warning("db pool close failed: %s", exc)
    _pool = None
    _ready = False


def _run(coro):
    """Run an async coroutine from sync audit code (uses the app event loop)."""
    if _loop is None or not _loop.is_running():
        return asyncio.run(coro)
    future = asyncio.run_coroutine_threadsafe(coro, _loop)
    return future.result(timeout=15)


async def _fetch_last_audit() -> dict | None:
    if not pool_ready():
        return None
    async with _pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT seq, ts, action, payload, prev_hash, hash
            FROM audit_log
            ORDER BY seq DESC
            LIMIT 1
            """
        )
    if row is None:
        return None
    return {
        "seq": int(row["seq"]),
        "ts": row["ts"].isoformat().replace("+00:00", "Z"),
        "action": row["action"],
        "payload": orjson.loads(row["payload"]) if isinstance(row["payload"], str) else dict(row["payload"]),
        "prev_hash": row["prev_hash"],
        "hash": row["hash"],
    }


async def _fetch_all_audit() -> list[dict]:
    if not pool_ready():
        return []
    async with _pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT seq, ts, action, payload, prev_hash, hash
            FROM audit_log
            ORDER BY seq ASC
            """
        )
    out: list[dict] = []
    for row in rows:
        payload = row["payload"]
        if isinstance(payload, str):
            payload = orjson.loads(payload)
        out.append({
            "seq": int(row["seq"]),
            "ts": row["ts"].isoformat().replace("+00:00", "Z"),
            "action": row["action"],
            "payload": dict(payload),
            "prev_hash": row["prev_hash"],
            "hash": row["hash"],
        })
    return out


async def _insert_audit(record: dict) -> bool:
    if not pool_ready():
        return False
    try:
        async with _pool.acquire() as conn:
            await conn.execute(
                """
                INSERT INTO audit_log (seq, ts, action, payload, prev_hash, hash)
                VALUES ($1, $2::timestamptz, $3, $4::jsonb, $5, $6)
                """,
                int(record["seq"]),
                record["ts"],
                record["action"],
                orjson.dumps(record.get("payload", {})).decode("utf-8"),
                record["prev_hash"],
                record["hash"],
            )
        return True
    except Exception as exc:  # noqa: BLE001
        log.warning("audit postgres append failed: %s", exc)
        return False


def last_audit_record() -> dict | None:
    """Last audit row from Postgres when the pool is ready."""
    if not pool_ready():
        return None
    try:
        return _run(_fetch_last_audit())
    except Exception as exc:  # noqa: BLE001
        log.warning("audit postgres read failed: %s", exc)
        return None


def append_audit(record: dict) -> bool:
    """Persist one audit record to Postgres. Returns False on any failure."""
    if not pool_ready():
        return False
    try:
        return bool(_run(_insert_audit(record)))
    except Exception as exc:  # noqa: BLE001
        log.warning("audit postgres append failed: %s", exc)
        return False


def read_all_audit() -> list[dict] | None:
    """All audit rows from Postgres, or None when DB is not active."""
    if not pool_ready():
        return None
    try:
        return _run(_fetch_all_audit())
    except Exception as exc:  # noqa: BLE001
        log.warning("audit postgres read_all failed: %s", exc)
        return None


def verify_audit_chain(records: list[dict] | None = None) -> bool | None:
    """Verify hash chain in Postgres. None when DB is not active."""
    from backend.core.audit import GENESIS as FILE_GENESIS, _hash  # noqa: PLC0415

    if not pool_ready():
        return None
    try:
        rows = records if records is not None else read_all_audit()
        if rows is None:
            return None
        prev = FILE_GENESIS
        for i, rec in enumerate(rows):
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
    except Exception as exc:  # noqa: BLE001
        log.warning("audit postgres verify failed: %s", exc)
        return None