"""Load + clean the REAL event feed once at lifespan (for live replay).

Source of truth = the anonymized Astram event CSV (``PATHS["data_csv"]`` — the
same 8k-row file the ml/ pipeline trains on). Tiny, so we load the whole thing
into memory at startup and serve it per-day. Reads are O(1) dict lookups.

Cleaning done here (once):
  * parse ``start_datetime`` with ``format="mixed", utc=True`` — the file mixes
    microsecond precision, so the default parser silently NaTs ~100 rows;
    ``format="mixed"`` parses every row.
  * map ``corridor`` (a corridor NAME, e.g. "Mysore Road", or the sentinel
    "Non-corridor") → the 0-20 ``corridor_id`` via ``corridors.csv`` name match.
  * derive a 3-level ``tier`` from priority + road-closure.
  * treat 0.0 end-coords as null (the CSV uses 0 as "no end point").
  * drop rows with no usable ``start_datetime`` or lat/lon.
  * DROP ``veh_no`` (vehicle plate = PII): never read into the cache.

Robust: a missing/unreadable file logs a warning and yields an empty store
(the app still boots; ``/events`` and ``/events/meta`` return honest empties).
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

import backend  # noqa: F401 - sys.path bootstrap (puts ml/ on sys.path)
from src.config import PATHS

log = logging.getLogger("prahari.events")

# Columns we actually read from the CSV. veh_no is intentionally absent (PII).
_USECOLS = [
    "id", "event_type", "latitude", "longitude", "endlatitude", "endlongitude",
    "event_cause", "requires_road_closure", "start_datetime", "end_datetime",
    "status", "veh_type", "corridor", "priority", "reason_breakdown",
    "resolved_datetime", "zone", "junction",
]


@dataclass
class EventStore:
    """In-memory replay index. ``by_date`` maps YYYY-MM-DD → sorted event dicts."""

    by_date: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    counts_by_date: dict[str, int] = field(default_factory=dict)
    best_day: str | None = None

    @property
    def dates(self) -> list[str]:
        return sorted(self.by_date)

    @property
    def total(self) -> int:
        return sum(self.counts_by_date.values())


def load_events(settings=None) -> EventStore:
    """Load + clean the event CSV into an :class:`EventStore`. Never raises."""
    try:
        return _load()
    except Exception as exc:  # noqa: BLE001 - file missing / unreadable
        log.warning("[events] failed to load events feed: %s", exc)
        return EventStore()


def _load() -> EventStore:
    path = PATHS["data_csv"]
    df = pd.read_csv(path, usecols=lambda c: c in _USECOLS, low_memory=False)
    name_to_id = _corridor_name_map()

    n_raw = len(df)
    store = EventStore()
    n_dropped_dt = n_dropped_coord = n_mapped = 0

    # Vectorized parse/clean (fast, and avoids per-row to_datetime overhead).
    ts_start = pd.to_datetime(df["start_datetime"], format="mixed", utc=True, errors="coerce")
    ts_end = pd.to_datetime(df.get("end_datetime"), format="mixed", utc=True, errors="coerce")
    ts_res = pd.to_datetime(df.get("resolved_datetime"), format="mixed", utc=True, errors="coerce")
    lat = pd.to_numeric(df["latitude"], errors="coerce")
    lon = pd.to_numeric(df["longitude"], errors="coerce")
    end_lat = pd.to_numeric(df.get("endlatitude"), errors="coerce")
    end_lon = pd.to_numeric(df.get("endlongitude"), errors="coerce")

    for i in range(n_raw):
        t0 = ts_start.iloc[i]
        if pd.isna(t0):
            n_dropped_dt += 1
            continue
        la, lo = lat.iloc[i], lon.iloc[i]
        if pd.isna(la) or pd.isna(lo) or (la == 0 and lo == 0):
            n_dropped_coord += 1
            continue

        corr_name = _clean_str(df["corridor"].iloc[i])
        corr_id = name_to_id.get(corr_name) if corr_name else None
        if corr_id is not None:
            n_mapped += 1

        ela, elo = end_lat.iloc[i], end_lon.iloc[i]
        priority = _clean_str(df["priority"].iloc[i])
        closure = _as_bool(df["requires_road_closure"].iloc[i])

        ev = {
            "id": str(df["id"].iloc[i]),
            "corridor_id": corr_id,
            "corridor_name": corr_name if corr_id is not None else None,
            "ts_start": _iso(t0),
            "ts_end": _iso(ts_end.iloc[i]) if i < len(ts_end) else None,
            "resolved_at": _iso(ts_res.iloc[i]) if i < len(ts_res) else None,
            "lat": float(la),
            "lon": float(lo),
            "end_lat": (None if pd.isna(ela) or ela == 0 else float(ela)),
            "end_lon": (None if pd.isna(elo) or elo == 0 else float(elo)),
            "type": _clean_str(df["event_type"].iloc[i]) or "unknown",
            "cause": _clean_str(df["event_cause"].iloc[i]),
            "veh_type": _clean_str(df["veh_type"].iloc[i]),
            "reason_breakdown": _clean_str(df["reason_breakdown"].iloc[i]),
            "priority": priority,
            "requires_road_closure": closure,
            "status": _clean_str(df["status"].iloc[i]),
            "zone": _clean_str(df["zone"].iloc[i]),
            "junction": _clean_str(df["junction"].iloc[i]),
            "tier": _tier(priority, closure),
        }
        day = t0.strftime("%Y-%m-%d")
        store.by_date.setdefault(day, []).append(ev)

    for day, evs in store.by_date.items():
        evs.sort(key=lambda e: e["ts_start"])
        store.counts_by_date[day] = len(evs)

    store.best_day = _pick_best_day(store)
    log.info(
        "[events] loaded %d/%d rows over %d days | corridor-mapped=%d "
        "dropped(dt=%d, coord=%d) | best_day=%s (%d events)",
        store.total, n_raw, len(store.by_date), n_mapped,
        n_dropped_dt, n_dropped_coord, store.best_day,
        store.counts_by_date.get(store.best_day, 0) if store.best_day else 0,
    )
    return store


def _corridor_name_map() -> dict[str, int]:
    """{corridor name -> corridor_id} from corridors.csv. Empty if missing."""
    try:
        corr = pd.read_csv(PATHS["corridors"])
        return {str(n).strip(): int(i)
                for n, i in zip(corr["name"], corr["corridor_id"])}
    except Exception as exc:  # noqa: BLE001
        log.warning("[events] corridor map unavailable: %s", exc)
        return {}


def _tier(priority: str | None, closure: bool) -> str:
    """closure or top priority -> critical; high -> high; else watch."""
    p = (priority or "").strip().lower()
    if closure or p in {"critical", "highest", "p0", "urgent"}:
        return "critical"
    if p in {"high", "p1"}:
        return "high"
    return "watch"


def _pick_best_day(store: EventStore) -> str | None:
    """Curated demo day = most events; tie-break by most closures, then date."""
    if not store.by_date:
        return None

    def score(day: str) -> tuple[int, int, str]:
        evs = store.by_date[day]
        closures = sum(1 for e in evs if e["requires_road_closure"])
        return (len(evs), closures, day)

    return max(store.by_date, key=score)


def _iso(ts) -> str | None:
    return None if ts is None or pd.isna(ts) else ts.isoformat()


def _clean_str(v) -> str | None:
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    s = str(v).strip()
    return s or None


def _as_bool(v) -> bool:
    if isinstance(v, bool):
        return v
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return False
    return str(v).strip().lower() in {"true", "t", "1", "yes", "y"}
