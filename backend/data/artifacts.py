"""Load every ml/ artifact once into an :class:`AppCtx` (held on app.state).

Source of truth for the contest = ``ml/artifacts/*`` (parquet / npy / json /
pkl). Reads are O(1) lookups/filters over the in-memory frames. Robust: a
missing file logs a warning and sets the attr to ``None`` (the app still boots;
the affected endpoint returns an honest empty/None payload).

Load-time validation enforces ``src.contracts.MANIFEST`` column/key contracts:
  * dev/local: raise on schema violation (fail loud)
  * prod/contest: log.error + set artifact to None (degrade gracefully)

Hot reload: :func:`reload_all` swaps fresh frames into an existing ``AppCtx``
without a process restart. :func:`admin_trigger_refresh` is the guarded entry
point for drift/retrain hooks (no-op unless ``PRAHARI_REFRESH_ARTIFACTS`` is set).

Freshness semantics:
  * ``data_as_of`` (voice/ops) = latest Layer B artifact mtime, clamped to
    ``ctx.loaded_at``.
  * ``ctx.loaded_at`` = UTC timestamp when artifacts were last loaded/reloaded.
  * A scheduler that runs ``run_all.refresh_pipeline`` + ``reload_all`` makes
    live data genuinely current without restarting uvicorn.

Thin over ml/: corridor/forecast/tt machinery and the precompute context all
come from ``src.*`` + ``backend.precompute`` — no logic duplicated here.
"""
from __future__ import annotations

import json
import logging
import os
import pickle
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

import numpy as np
import pandas as pd

import backend  # noqa: F401 - path bootstrap (puts ml/ on sys.path)
from src.config import PATHS, Cfg
from src import contracts
from backend import precompute
from backend.data.cache import Cache
from backend.data.events import EventStore, load_events

log = logging.getLogger("prahari.artifacts")

_DEV_ENVS = frozenset({"dev", "development", "local", "test"})


@dataclass
class AppCtx:
    """Everything loaded once at lifespan, read by services/routers."""

    cfg: Cfg
    corridors: pd.DataFrame | None
    forecast: pd.DataFrame | None
    staffing: pd.DataFrame | None
    allocation: pd.DataFrame | None
    alloc_summary: dict
    diversions: dict
    frames: dict          # {"frames": {(date,shift,p): {...}}, "meta": {...}}
    metrics: dict
    severity_corridor: pd.DataFrame | None
    severity_events: pd.DataFrame | None
    clearance_corridor: pd.DataFrame | None
    post_event: dict | None
    tt: np.ndarray | None
    pc_ctx: dict          # precompute.load_context() (corridors, tt, coverage, q, vuln, names, ...)
    events: EventStore    # real event feed for live replay (by_date / best_day)
    cache: Cache
    loaded_at: datetime   # UTC timestamp when artifacts were loaded into memory


def _is_dev(settings) -> bool:
    env = str(getattr(settings, "env", "contest") or "contest").lower()
    return env in _DEV_ENVS


def _validate_loaded(name: str, obj: Any, settings) -> Any:
    """Validate against MANIFEST; dev raises, prod degrades to None/{}."""
    if obj is None:
        return None
    try:
        contracts.validate_artifact(name, obj)
        return obj
    except Exception as exc:  # noqa: BLE001
        if _is_dev(settings):
            raise
        log.error("[artifacts] schema violation for %s: %s", name, exc)
        if isinstance(obj, dict):
            return {}
        return None


def _safe(fn, label: str, default: Any = None) -> Any:
    """Run a loader, warn + return ``default`` on any failure."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        log.warning("[artifacts] failed to load %s: %s", label, exc)
        return default


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _load_pickle(path: str) -> dict:
    with open(path, "rb") as fh:
        return pickle.load(fh)


def _art_path(name: str) -> str:
    return os.path.join(PATHS["artifacts"], name)


def _read_parquet(path: str, name: str, settings) -> pd.DataFrame | None:
    if not os.path.isfile(path):
        return None
    df = pd.read_parquet(path)
    return _validate_loaded(name, df, settings)


def _read_json_artifact(path: str, name: str, settings) -> dict:
    if not os.path.isfile(path):
        return {}
    obj = _load_json(path)
    validated = _validate_loaded(name, obj, settings)
    return validated if isinstance(validated, dict) else {}


def _load_artifact_frames(settings) -> dict[str, Any]:
    """Load + validate all Layer B parquet/json artifacts."""
    return {
        "corridors": _safe(lambda: pd.read_csv(PATHS["corridors"]), "corridors.csv"),
        "forecast": _safe(
            lambda: _read_parquet(PATHS["forecast"], "forecast", settings),
            "forecast.parquet",
        ),
        "staffing": _safe(
            lambda: _read_parquet(PATHS["staffing"], "staffing", settings),
            "staffing.parquet",
        ),
        "allocation": _safe(
            lambda: _read_parquet(PATHS["allocation"], "allocation", settings),
            "allocation.parquet",
        ),
        "alloc_summary": _safe(
            lambda: _read_json_artifact(PATHS["allocation_summary"], "allocation_summary", settings),
            "allocation_summary.json",
            default={},
        ),
        "diversions": _safe(
            lambda: _read_json_artifact(PATHS["diversions"], "diversions", settings),
            "diversions.json",
            default={},
        ),
        "metrics": _safe(
            lambda: _read_json_artifact(PATHS["metrics"], "metrics", settings),
            "metrics.json",
            default={},
        ),
        "severity_corridor": _safe(
            lambda: _read_parquet(PATHS["severity_corridor"], "severity_corridor", settings),
            "severity_corridor.parquet",
        ),
        "clearance_corridor": _safe(
            lambda: _read_parquet(PATHS["clearance_corridor"], "clearance_corridor", settings),
            "clearance_corridor.parquet",
        ),
        "severity_events": _safe(
            lambda: pd.read_parquet(_art_path("severity_events.parquet")),
            "severity_events.parquet",
        ),
        "post_event": _safe(
            lambda: _load_json(_art_path("post_event_report.json")),
            "post_event_report.json",
        ),
        "frames": _safe(
            lambda: _load_pickle(PATHS["frames"]),
            "frames.pkl",
            default={"frames": {}, "meta": {}},
        ),
        "tt": _safe(lambda: np.load(PATHS["tt_matrix"]), "tt_matrix.npy"),
    }


def _apply_frames(ctx: AppCtx, frames: dict[str, Any], loaded_at: datetime) -> None:
    ctx.corridors = frames.get("corridors")
    ctx.forecast = frames.get("forecast")
    ctx.staffing = frames.get("staffing")
    ctx.allocation = frames.get("allocation")
    ctx.alloc_summary = frames.get("alloc_summary") or {}
    ctx.diversions = frames.get("diversions") or {}
    ctx.metrics = frames.get("metrics") or {}
    ctx.severity_corridor = frames.get("severity_corridor")
    ctx.severity_events = frames.get("severity_events")
    ctx.clearance_corridor = frames.get("clearance_corridor")
    ctx.post_event = frames.get("post_event")
    ctx.frames = frames.get("frames") or {"frames": {}, "meta": {}}
    ctx.tt = frames.get("tt")
    ctx.loaded_at = loaded_at
    ctx.pc_ctx = _safe(lambda: precompute.load_context(ctx.cfg), "precompute.load_context", default={}) or {}


def load_all(settings) -> AppCtx:
    """Load all artifacts into an :class:`AppCtx`. Never raises on a missing file."""
    cfg = Cfg()
    loaded_at = datetime.now(timezone.utc)
    frames = _load_artifact_frames(settings)
    events = load_events(settings)
    cache = Cache()

    ctx = AppCtx(
        cfg=cfg,
        corridors=frames.get("corridors"),
        forecast=frames.get("forecast"),
        staffing=frames.get("staffing"),
        allocation=frames.get("allocation"),
        alloc_summary=frames.get("alloc_summary") or {},
        diversions=frames.get("diversions") or {},
        frames=frames.get("frames") or {"frames": {}, "meta": {}},
        metrics=frames.get("metrics") or {},
        severity_corridor=frames.get("severity_corridor"),
        severity_events=frames.get("severity_events"),
        clearance_corridor=frames.get("clearance_corridor"),
        post_event=frames.get("post_event"),
        tt=frames.get("tt"),
        pc_ctx={},
        events=events,
        cache=cache,
        loaded_at=loaded_at,
    )
    ctx.pc_ctx = _safe(lambda: precompute.load_context(cfg), "precompute.load_context", default={}) or {}
    _log_summary(ctx)
    return ctx


def reload_all(ctx: AppCtx, settings) -> dict[str, Any]:
    """Hot-reload Layer B artifacts into an existing ``AppCtx`` (no process restart).

    Swaps parquet/json/pickle frames in place, refreshes ``pc_ctx``, and bumps
    ``ctx.loaded_at``. Does not reset ``events`` or ``cache``.
    """
    loaded_at = datetime.now(timezone.utc)
    before = ctx.loaded_at
    frames = _load_artifact_frames(settings)
    _apply_frames(ctx, frames, loaded_at)
    _log_summary(ctx)
    summary = {
        "status": "reloaded",
        "reloaded_at": loaded_at.isoformat(),
        "previous_loaded_at": before.isoformat(),
        "forecast_rows": 0 if ctx.forecast is None else len(ctx.forecast),
        "allocation_rows": 0 if ctx.allocation is None else len(ctx.allocation),
        "severity_rows": 0 if ctx.severity_corridor is None else len(ctx.severity_corridor),
        "clearance_rows": 0 if ctx.clearance_corridor is None else len(ctx.clearance_corridor),
    }
    log.info("[artifacts] reload_all complete: %s", summary)
    return summary


def _refresh_enabled() -> bool:
    return os.environ.get("PRAHARI_REFRESH_ARTIFACTS", "").lower() in ("1", "true", "yes")


def admin_trigger_refresh(
    ctx: AppCtx,
    settings,
    *,
    force: bool = False,
    drift_report: dict | None = None,
) -> dict[str, Any]:
    """Guarded admin hook: rebuild artifacts + reload ctx.

    Default is no-op. Requires ``PRAHARI_REFRESH_ARTIFACTS=1`` unless ``force=True``.
    When ``drift_report`` is supplied, also requires ``should_retrain=True`` unless forced.

    Intended for ``/drift`` or an internal scheduler — not exposed as a public route.
    """
    if not force and not _refresh_enabled():
        return {"status": "skipped", "reason": "PRAHARI_REFRESH_ARTIFACTS not enabled"}
    if drift_report is not None and not force and not drift_report.get("should_retrain"):
        return {"status": "skipped", "reason": "drift below retrain threshold"}

    try:
        from ml.run_all import refresh_pipeline

        refresh_pipeline(ctx.cfg)
        reload_summary = reload_all(ctx, settings)
        return {
            "status": "refreshed",
            "pipeline": "run_all.refresh_pipeline",
            "reload": reload_summary,
        }
    except Exception as exc:  # noqa: BLE001
        log.error("[artifacts] admin_trigger_refresh failed: %s", exc)
        return {"status": "failed", "error": str(exc)}


def _log_summary(ctx: AppCtx) -> None:
    n_corr = 0 if ctx.corridors is None else len(ctx.corridors)
    n_fc = 0 if ctx.forecast is None else len(ctx.forecast)
    n_sev = 0 if ctx.severity_corridor is None else len(ctx.severity_corridor)
    n_clr = 0 if ctx.clearance_corridor is None else len(ctx.clearance_corridor)
    n_frames = len((ctx.frames or {}).get("frames", {}))
    n_events = 0 if ctx.events is None else ctx.events.total
    log.info(
        "[artifacts] loaded: corridors=%d forecast_rows=%d severity=%d clearance=%d "
        "frames=%d tt=%s pc_ctx=%s events=%d loaded_at=%s",
        n_corr, n_fc, n_sev, n_clr, n_frames,
        None if ctx.tt is None else tuple(ctx.tt.shape),
        bool(ctx.pc_ctx), n_events,
        ctx.loaded_at.isoformat(),
    )
