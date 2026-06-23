"""Small shared helpers: shift mapping + date resolution.

API shift ids are 1/2/3 (human-facing); the artifacts use internal 0/1/2 (see
``src.config.SHIFT_LABELS``). Dates in ``forecast.parquet`` / ``frames.pkl`` are
strings ("YYYY-MM-DD"); we keep date handling consistent with that storage.
"""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:  # avoid import cycle at runtime
    from backend.data.artifacts import AppCtx


class BadRequest(ValueError):
    """Client error -> mapped to HTTP 422 by the RFC-7807 handler."""


def shift_to_internal(s: int) -> int:
    """Map API shift 1/2/3 -> internal 0/1/2. Raise :class:`BadRequest` if not 1..3."""
    try:
        s = int(s)
    except (TypeError, ValueError):
        raise BadRequest(f"shift must be an integer in 1..3, got {s!r}")
    if s not in (1, 2, 3):
        raise BadRequest(f"shift must be in 1..3, got {s}")
    return s - 1


def shift_to_api(internal: int) -> int:
    """Map internal 0/1/2 -> API shift 1/2/3. Raise :class:`BadRequest` if not 0..2."""
    try:
        internal = int(internal)
    except (TypeError, ValueError):
        raise BadRequest(f"shift must be an integer in 0..2, got {internal!r}")
    if internal not in (0, 1, 2):
        raise BadRequest(f"shift must be in 0..2, got {internal}")
    return internal + 1


def _frame_dates(ctx: "AppCtx") -> list[str]:
    """Dates present in frames meta (preferred for replay)."""
    meta = (ctx.frames or {}).get("meta", {}) if ctx.frames else {}
    dates = meta.get("demo_dates") or []
    return [str(d) for d in dates]


def _forecast_dates(ctx: "AppCtx") -> list[str]:
    """All dates present in the forecast (strings)."""
    if ctx.forecast is None or "date" not in ctx.forecast.columns:
        return []
    return sorted(str(d) for d in ctx.forecast["date"].unique())


def available_dates(ctx: "AppCtx") -> list[str]:
    """Demo (frame) dates if present, else all forecast dates."""
    return _frame_dates(ctx) or _forecast_dates(ctx)


def default_date(ctx: "AppCtx") -> str | None:
    """First sensible demo date (frames meta first, else earliest forecast date)."""
    fd = _frame_dates(ctx)
    if fd:
        return fd[0]
    fc = _forecast_dates(ctx)
    return fc[0] if fc else None


def resolve_date(ctx: "AppCtx", date: str | None) -> str:
    """Return a valid date key present in forecast/frames.

    ``None`` / empty -> the default demo date. A provided date is validated
    against the known set; unknown dates raise :class:`BadRequest`.
    """
    avail = available_dates(ctx)
    if not avail:
        raise BadRequest("no dates available (forecast/frames not loaded)")
    if date is None or str(date).strip() == "":
        d = default_date(ctx)
        return d if d is not None else avail[0]
    date = str(date).strip()
    if date in set(avail):
        return date
    # also accept any date present in the full forecast even if not a demo date
    if date in set(_forecast_dates(ctx)):
        return date
    raise BadRequest(
        f"unknown date {date!r}; available e.g. {avail[:3]}{' ...' if len(avail) > 3 else ''}"
    )
