"""Praharī FastAPI app — thin transport/orchestration over the ml/ core.

Run from ROOT:  ``uvicorn backend.main:app --reload``

Lifespan loads every artifact once into ``app.state.appctx`` (never per-request).
orjson responses; CORS; request-id + structured logging; RFC-7807 errors.

Routers (FIXED list) — A (read side): health, corridors, forecast, frames,
staffing. B (write/AI side): optimize, simulate, divert, inject, briefing,
incidents, deployments, chat, stream, audit, model. B's modules are built
concurrently; each is included defensively so the app still boots if one is
mid-edit (a warning is logged) — at test time all are present.
"""
from __future__ import annotations

import importlib
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse

import backend  # noqa: F401 - sys.path bootstrap (ml/ + ROOT) — must be first
from backend.core.errors import register_error_handlers
from backend.core.logging import REQUEST_ID_HEADER, configure_logging
from backend.data import artifacts as artifacts_mod
from backend.data import db as db_mod
from backend.settings import settings

log = logging.getLogger("prahari.main")

# FIXED router list. (module_name, required) — A's are required; B's are optional
# only during the concurrent build, included by name as soon as they exist.
_A_ROUTERS = ["health", "corridors", "forecast", "frames", "staffing", "events"]
_B_ROUTERS = [
    "optimize", "simulate", "divert", "inject", "briefing",
    "incidents", "deployments", "chat", "stream", "audit", "model",
    "actions", "close_corridor", "bandobast", "advisory", "hotspots",
    "anomalies", "validation", "corridor_detail", "shift_plan",
    "integrations", "voice", "voice_context", "voice_turn", "rag", "hawkes", "clearance", "drift",
    "draft_order", "surge", "green_corridor", "triage", "vision", "alert_settings",
    "severity", "post_event", "diversions", "allocation",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log.info("loading artifacts", extra={"env": settings.env})
    await db_mod.init(settings)
    app.state.appctx = artifacts_mod.load_all(settings)
    from backend.routers.drift import warm_drift_cache

    app.state.drift_report = warm_drift_cache()
    log.info("startup complete")
    try:
        yield
    finally:
        ctx = getattr(app.state, "appctx", None)
        if ctx is not None and getattr(ctx, "cache", None) is not None:
            ctx.cache.close()
        await db_mod.close()
        log.info("shutdown complete")


def _include_routers(app: FastAPI) -> None:
    """Import + include every router. A required; B best-effort during build."""
    for name in _A_ROUTERS:
        mod = importlib.import_module(f"backend.routers.{name}")
        app.include_router(mod.router)
    for name in _B_ROUTERS:
        try:
            mod = importlib.import_module(f"backend.routers.{name}")
            app.include_router(mod.router)
        except Exception as exc:  # noqa: BLE001 - B module mid-build / missing
            log.warning("router %s not included yet: %s", name, exc)


def create_app() -> FastAPI:
    app = FastAPI(
        title="Praharī API",
        version="0.1.0",
        description="Thin FastAPI service over the ml/ core (BTP incident pre-positioning).",
        default_response_class=ORJSONResponse,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=[REQUEST_ID_HEADER],
    )
    # request-id + one structured access log line per request
    app.middleware("http")(_request_id_logging)

    register_error_handlers(app)
    _include_routers(app)
    return app


async def _request_id_logging(request, call_next):
    """Stamp X-Request-ID and emit a structured access log (functional middleware)."""
    import time
    import uuid

    rid = request.headers.get(REQUEST_ID_HEADER) or uuid.uuid4().hex
    request.state.request_id = rid
    t0 = time.perf_counter()
    access = logging.getLogger("prahari.access")
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        response.headers[REQUEST_ID_HEADER] = rid
        return response
    finally:
        access.info("request", extra={
            "request_id": rid,
            "method": request.method,
            "path": request.url.path,
            "status": status,
            "duration_ms": round((time.perf_counter() - t0) * 1000.0, 2),
        })


app = create_app()
