"""Load every ml/ artifact once into an :class:`AppCtx` (held on app.state).

Source of truth for the contest = ``ml/artifacts/*`` (parquet / npy / json /
pkl). Reads are O(1) lookups/filters over the in-memory frames. Robust: a
missing file logs a warning and sets the attr to ``None`` (the app still boots;
the affected endpoint returns an honest empty/None payload).

Thin over ml/: corridor/forecast/tt machinery and the precompute context all
come from ``src.*`` + ``backend.precompute`` — no logic duplicated here.
"""
from __future__ import annotations

import json
import logging
import pickle
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

import backend  # noqa: F401 - path bootstrap (puts ml/ on sys.path)
from src.config import PATHS, Cfg
from backend import precompute
from backend.data.cache import Cache
from backend.data.events import EventStore, load_events

log = logging.getLogger("prahari.artifacts")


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
    tt: np.ndarray | None
    pc_ctx: dict          # precompute.load_context() (corridors, tt, coverage, q, vuln, names, ...)
    events: EventStore    # real event feed for live replay (by_date / best_day)
    cache: Cache


def _safe(fn, label: str, default: Any = None) -> Any:
    """Run a loader, warn + return ``default`` on any failure."""
    try:
        return fn()
    except Exception as exc:  # noqa: BLE001
        log.warning("[artifacts] failed to load %s: %s", label, exc)
        return default


def load_all(settings) -> AppCtx:
    """Load all artifacts into an :class:`AppCtx`. Never raises on a missing file."""
    cfg = Cfg()

    corridors = _safe(lambda: pd.read_csv(PATHS["corridors"]), "corridors.csv")
    forecast = _safe(lambda: pd.read_parquet(PATHS["forecast"]), "forecast.parquet")
    staffing = _safe(lambda: pd.read_parquet(PATHS["staffing"]), "staffing.parquet")
    allocation = _safe(lambda: pd.read_parquet(PATHS["allocation"]), "allocation.parquet")
    alloc_summary = _safe(lambda: _load_json(PATHS["allocation_summary"]),
                          "allocation_summary.json", default={})
    diversions = _safe(lambda: _load_json(PATHS["diversions"]), "diversions.json", default={})
    metrics = _safe(lambda: _load_json(PATHS["metrics"]), "metrics.json", default={})
    frames = _safe(lambda: _load_pickle(PATHS["frames"]), "frames.pkl",
                   default={"frames": {}, "meta": {}})
    tt = _safe(lambda: np.load(PATHS["tt_matrix"]), "tt_matrix.npy")

    # precompute context (re-uses src.* machinery; needs forecast + corridors present).
    pc_ctx = _safe(lambda: precompute.load_context(cfg), "precompute.load_context", default={})

    # real event feed for live replay (loader is itself graceful).
    events = load_events(settings)

    cache = Cache()

    ctx = AppCtx(
        cfg=cfg,
        corridors=corridors,
        forecast=forecast,
        staffing=staffing,
        allocation=allocation,
        alloc_summary=alloc_summary or {},
        diversions=diversions or {},
        frames=frames or {"frames": {}, "meta": {}},
        metrics=metrics or {},
        tt=tt,
        pc_ctx=pc_ctx or {},
        events=events,
        cache=cache,
    )
    _log_summary(ctx)
    return ctx


def _load_json(path: str) -> dict:
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def _load_pickle(path: str) -> dict:
    with open(path, "rb") as fh:
        return pickle.load(fh)


def _log_summary(ctx: AppCtx) -> None:
    n_corr = 0 if ctx.corridors is None else len(ctx.corridors)
    n_fc = 0 if ctx.forecast is None else len(ctx.forecast)
    n_frames = len((ctx.frames or {}).get("frames", {}))
    n_events = 0 if ctx.events is None else ctx.events.total
    log.info(
        "[artifacts] loaded: corridors=%d forecast_rows=%d frames=%d tt=%s pc_ctx=%s events=%d",
        n_corr, n_fc, n_frames,
        None if ctx.tt is None else tuple(ctx.tt.shape),
        bool(ctx.pc_ctx), n_events,
    )
