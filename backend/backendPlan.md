# Praharī — Backend Implementation Plan

> FastAPI service for **Praharī** (BTP incident pre-positioning, Theme 2). The backend is a **thin transport + orchestration layer over the existing `ml/` core** — it does not re-implement any model/OR logic. It serves the contracts the frontend expects (`frontend/frontendPlan.md` §16) and the production stack (`docs/PRODUCTION_STACK.md` §10), and adds AI, voice, realtime, auth, and audit.
>
> Lives at `backend/`. Imports `ml/src` via path bootstrap. Companion to `frontend/frontendPlan.md`.

---

## 0. TL;DR

| | |
|---|---|
| **Role** | Thin FastAPI service over `ml/src` — transport, caching, AI, voice, realtime, auth, audit. **No model/OR logic duplicated.** |
| **Stack** | FastAPI + uvicorn · Pydantic v2 / pydantic-settings · orjson · sse-starlette · `run_in_threadpool` for blocking solves |
| **Data** | **Contest:** read `ml/artifacts/*` (parquet/npy/json/pkl) — offline, dataset-only. **Production:** one PostgreSQL 17 (PostGIS + TimescaleDB + pgvector) + Valkey cache. |
| **AI** | LiteLLM proxy → Claude/Gemini · Pydantic-AI agent · local MCP tools wrapping forecast/optimize/divert/RAG · grounding-verify · template fallback |
| **Voice** | `/voice/stt` (Sarvam Saaras) + `/voice/tts` (Sarvam Bulbul) — **I/O adapters only**, never auto-execute (HITL) |
| **Realtime** | SSE `/stream/alerts` (sse-starlette). Contest = **dataset replay**; production = real feeds (user's integration) |
| **Auth** | Keycloak OIDC JWT + RBAC by rank; contest = mock session |
| **Trust** | Hash-chained audit log; every proposal requires explicit human **Approve**; `/model-card`; **predicts roads/junctions/corridors — never persons** |
| **Cloud** | Cloud-agnostic container; deploy is the user's job (no AWS/GCP specifics here) |
| **First pass = B0–B4** (artifact-backed REST + SSE replay + briefing), offline/dataset-only — unblocks frontend P0–P5. |

---

## 1. Role & principles

1. **Thin over `ml/`.** Every endpoint calls an existing `ml/src` function (or a `backend/precompute.py` pure helper). The backend owns transport, validation, caching, auth, streaming, audit — **not** forecasting or optimization. One source of truth for math: `ml/`.
2. **Predict-then-optimize, stated honestly.** Forecast = **LEARNED**; placement/diversion/staffing/sim = **PRESCRIBED**. Response payloads carry this distinction; the API never claims a model "learned optimal manpower."
3. **Human-in-the-loop.** Optimizer/diversion/briefing/AI outputs are **proposals**. Applying them (publish deployment, dispatch, acknowledge) is a separate authenticated `POST` that writes to the audit log.
4. **Offline-first for the contest.** Dataset-only: the service reads `ml/artifacts/*`; no external data ingestion. External **LLM (LiteLLM) and Sarvam voice are allowed tools** (not datasets), behind feature flags + template/offline fallbacks.
5. **Roads, not persons.** Schemas model corridors/junctions/segments only. No person entities, no demographic fields. Enforced at the type level.
6. **Stable contracts.** The REST/SSE surface is frozen against `frontend/frontendPlan.md` §16 and emitted as OpenAPI → the frontend generates types from it (zero drift).
7. **Cloud-agnostic.** Standard container, env-driven config, no provider lock-in. Deployment (GCP/AWS/NIC) is the user's responsibility.

---

## 2. Architecture

```
                 ┌───────────────────────── Next.js frontend ─────────────────────────┐
                 │   typed openapi-fetch client · EventSource · /api/py rewrite        │
                 └───────────────────────────────┬────────────────────────────────────┘
                                                 │ REST (orjson) + SSE
┌────────────────────────────────────────────────▼───────────────────────────────────┐
│ FastAPI (backend/)                                                                   │
│  routers/  ──►  services/  ──►  ml/src  (forecast, optimize, diversion, simulate,     │
│   (transport)    (orchestration)         briefing)  +  backend/precompute.py helpers  │
│      │               │                                                                │
│      ├─ ai/      (Pydantic-AI agent · MCP tools · grounding) ──► LiteLLM ─► Claude/Gemini
│      ├─ voice/   (Sarvam Saaras STT · Bulbul TTS) ─────────────► Sarvam                │
│      ├─ data/    (artifacts loader | asyncpg pool | Valkey cache)                      │
│      └─ core/    (security · audit hash-chain · logging · errors)                      │
│                                                                                       │
│  app.state (loaded once at lifespan): model.pkl · corridors · tt_matrix · cfg · cache │
└───────────────────────────────┬──────────────────────────────────────────────────────┘
                                 │
        Contest: ml/artifacts/*  │  Production: PostgreSQL 17 (PostGIS+Timescale+pgvector) + Valkey
```

**Request flow:** router validates (Pydantic) → service checks Valkey cache → calls `ml/src` (blocking solves wrapped in `run_in_threadpool`) → caches → `ORJSONResponse` (or Arrow for big geo). AI and voice are side surfaces that reuse the same services as tools.

---

## 3. Tech stack (pinned, justified)

| Layer | Pick | Why |
|---|---|---|
| Framework | **FastAPI** + **uvicorn** (uvloop/httptools) | async, OpenAPI out of the box, Pydantic-native |
| Validation/config | **Pydantic v2** + **pydantic-settings** | typed contracts + env config |
| Serialization | **orjson** (`ORJSONResponse`) + **pyarrow** | fast JSON; Arrow for big geo (`/frames`) |
| Streaming | **sse-starlette** | `/chat` token stream + `/stream/alerts` |
| Concurrency | Starlette **`run_in_threadpool`** | wrap blocking LightGBM/HiGHS/PuLP solves |
| Cache | **Valkey** (redis-py/redis-asyncio) | result cache keyed by `sha256(params)`; pub/sub for SSE |
| DB (prod) | **PostgreSQL 17** + **PostGIS** + **TimescaleDB** + **pgvector** via **asyncpg** | geometry + incident hypertable + SOP embeddings |
| AI gateway | **LiteLLM** proxy | one endpoint → Claude (Sonnet/Haiku) + Gemini Flash; fallback, budgets, Langfuse |
| Agents | **Pydantic-AI** + **local MCP** tools | typed tool-calls over forecast/optimize/divert/RAG |
| Voice | **Sarvam** (Saaras STT, Bulbul TTS) via **httpx** | Kannada/English I/O adapters |
| Auth | **Keycloak** OIDC; **authlib**/**python-jose** JWT verify | RBAC by rank |
| HTTP client | **httpx** (async) | Sarvam, LiteLLM, Mappls (prod) |
| Observability | structured logging + request-id; **Langfuse** (LLM traces) | debuggable, auditable |
| Tests | **pytest** + **httpx.AsyncClient** + **schemathesis** | unit, contract, OpenAPI parity |

**Env:** runs where it can `import src.*` (the `ml/` deps: lightgbm, pulp, mapie, geopandas, …) **plus** the FastAPI stack. Contest: extend the **aisehack** conda env (`/home/raj/anaconda3/envs/aisehack`) with `fastapi uvicorn[standard] sse-starlette orjson pyarrow httpx pydantic-settings`. Production adds `asyncpg redis pydantic-ai litellm authlib langfuse`.

---

## 4. Contest vs production

| Concern | Contest (06-21, offline, dataset-only) | Production / finale |
|---|---|---|
| Data source | `ml/artifacts/*` (parquet/npy/json/pkl) loaded into `app.state` | PostgreSQL (PostGIS/Timescale/pgvector) |
| Incidents (SSE) | **dataset replay** (time-accelerated from the provided data) | real feed (user integrates ASTraM/CCTV — out of contest scope) |
| Maps/travel-time | haversine `tt_matrix.npy` (offline) | Mappls Distance Matrix (prod) |
| LLM | LiteLLM if key present, else **template** | LiteLLM (Claude/Gemini) + Langfuse |
| Voice | Sarvam if key present, else off (keyboard) | Sarvam Saaras/Bulbul |
| Auth | mock session (single role) | Keycloak OIDC + RBAC |
| Cache/DB | in-process + optional Valkey | Valkey + Postgres (managed) |

**Hard rule:** the contest build ingests **no external dataset/live feed** (that = disqualification). LLM/Sarvam are tools, gated by flags, with offline fallbacks.

---

## 5. File structure

```
backend/
├── main.py                  # FastAPI app, lifespan, middleware, router include, OpenAPI
├── _bootstrap.py            # put ml/ on sys.path (import src.*)  — shared by all modules
├── settings.py              # pydantic-settings (env, feature flags)
├── deps.py                  # DI: state accessors, current_user, cache, db, settings
├── precompute.py            # EXISTING — frame builder + PURE re-solve helpers (reused by routers/tools)
├── schemas/
│   ├── common.py            # Corridor, ShiftId, Problem(error), Page
│   ├── forecast.py optimize.py staffing.py simulate.py divert.py
│   ├── inject.py briefing.py incident.py chat.py voice.py audit.py
├── routers/
│   ├── corridors.py forecast.py frames.py optimize.py staffing.py
│   ├── simulate.py divert.py inject.py briefing.py
│   ├── incidents.py deployments.py bandobast.py            # HITL writes
│   ├── chat.py stream.py voice.py                          # AI + SSE + voice
│   ├── audit.py model.py health.py
├── services/                # thin orchestration over ml/src (no logic dup)
│   ├── forecast_svc.py optimize_svc.py staffing_svc.py simulate_svc.py
│   ├── divert_svc.py briefing_svc.py frames_svc.py
│   ├── alerts_svc.py        # dataset replay → SSE / pub-sub
│   └── audit_svc.py deployment_svc.py
├── ai/
│   ├── agent.py             # Pydantic-AI agent → LiteLLM
│   ├── tools.py             # forecast/optimize/divert/rag as MCP/local tools
│   ├── rag.py               # pgvector SOP retrieval (prod) / local index (contest)
│   ├── grounding.py         # verify cited numbers vs source; block ungrounded
│   └── prompts.py
├── voice/
│   ├── stt.py tts.py        # Sarvam Saaras / Bulbul adapters (httpx)
│   └── scripts.py           # templated alert/briefing TTS text (per locale)
├── data/
│   ├── artifacts.py         # load ml/artifacts/* into app.state (contest source of truth)
│   ├── db.py                # asyncpg pool (prod)
│   ├── cache.py             # Valkey client + sha256 keying + decorator
│   └── sql/{schema.sql, migrations/}   # PostGIS/Timescale/pgvector + seed-from-artifacts
├── core/
│   ├── security.py          # Keycloak OIDC JWT verify, RBAC dependency
│   ├── audit.py             # hash-chain append + verify
│   ├── logging.py errors.py # structured logs + request-id; RFC-7807 problem+json
├── tests/{unit, contract, conftest.py}
├── requirements.txt · Dockerfile · .env.example · README.md (exists)
```

---

## 6. App lifecycle

Load heavy artifacts **once** at startup into `app.state` (never per-request):

```python
# main.py
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.responses import ORJSONResponse
import backend._bootstrap            # puts ml/ on sys.path
from src.config import Cfg
from backend.data import artifacts, cache
from backend.settings import settings

@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.cfg     = Cfg()
    app.state.model   = artifacts.load_model()          # ml/artifacts/model.pkl
    app.state.corr    = artifacts.load_corridors()      # id,name,centroid,zone
    app.state.tt      = artifacts.load_tt_matrix()      # 21x21 npy
    app.state.forecast= artifacts.load_forecast()       # forecast.parquet (lazy/df)
    app.state.frames  = artifacts.load_frames()         # frames.pkl
    app.state.cache   = await cache.connect(settings)   # Valkey (optional in contest)
    yield
    await cache.close(app.state.cache)

app = FastAPI(title="Praharī API", default_response_class=ORJSONResponse, lifespan=lifespan)
```

`backend/_bootstrap.py` centralizes the `ml/` path insert (same pattern as `precompute.py`):

```python
import os, sys
_HERE = os.path.dirname(os.path.abspath(__file__))   # backend/
_ROOT = os.path.dirname(_HERE)                        # Round_2/
_ML   = os.path.join(_ROOT, "ml")
for p in (_ML, _ROOT):
    if p not in sys.path: sys.path.insert(0, p)
```

---

## 7. API contracts

Frozen against `frontend/frontendPlan.md` §16 + `docs/PRODUCTION_STACK.md` §10.2. JSON via orjson; large geo via Arrow.

| Method | Path | Role | Request | Response | `ml/` source | Cache |
|---|---|---|---|---|---|---|
| GET | `/corridors` | operator | — | `Corridor[]` (id,name,centroid,zone) | artifacts | long |
| GET | `/forecast?date&shift` | operator | — | `ForecastRow[]` (λ_point, λ_upper, conf) | `forecast.parquet` | med |
| GET | `/frames?date` | operator | — | `Frame[]` (Arrow) replay | `precompute.build_frames` / frames.pkl | long |
| POST | `/optimize` | inspector | `OptimizeReq` | `OptimizeRes` (placement, coverage_pct, exp_resp_min, gini) | `optimize.solve_mexclp` | by params |
| GET | `/staffing?date&shift` | inspector | — | `StaffingRow[]` (c_required, util, p_wait) | `staffing.parquet` / `optimize.build_staffing` | med |
| POST | `/simulate` | inspector | `SimReq` (placement,…) | `SimRes` (coverage, exp_resp, vs_baselines) | `simulate.expected_response` | by params |
| POST | `/divert` | operator | `DivertReq` | `DivertRes` (primary, alt, barricade, preempt) | `diversion.plan_diversion`/`barricade_spec` | by params |
| POST | `/inject-event` | inspector | `InjectReq` (corridor, magnitude) | re-solved `Frame` | `precompute` inject helper | by params |
| GET | `/briefing?date&shift` | inspector | — | `Briefing` (summary_text, orders[], grounded) | `briefing.make_briefing` | med |
| POST | `/chat` | operator | `ChatReq` (messages) | **SSE** token stream | `ai/agent` → LiteLLM | — |
| GET | `/stream/alerts` | operator | — | **SSE** `incident.new`/`alert.tier`/`kpi.update` | `alerts_svc` replay | — |
| POST | `/voice/stt` | operator | `audio, language` | `{transcript, confidence}` | Sarvam Saaras | — |
| POST | `/voice/tts` | operator | `{text, language, speaker?}` | audio stream | Sarvam Bulbul | — |
| POST | `/deployments` | inspector | `DeploymentReq` (placement, date, shift) | `{id, status}` + **audit** | — (persist) | — |
| POST | `/incidents/{id}/ack` | operator | — | `{ok}` + **audit** | — | — |
| POST | `/actions/{id}/approve` `…/override` | inspector | `OverridePatch?` | `{ok}` + **audit** | — | — |
| POST | `/bandobast/force` | ACP | `EventReq` (venue, crowd, time) | `ForcePlan` (officers, barricades, diversions) | `optimize` + heuristics | by params |
| GET | `/model-card` | operator | — | model card + metrics (`metrics.json`) | artifacts | long |
| GET | `/audit?filters` | DCP | — | audit entries + integrity | `core/audit` | — |
| GET | `/health` `/ready` | — | — | liveness / readiness | — | — |

**Schema examples** (Pydantic v2, `schemas/`):

```python
class ShiftId(int, Enum): S1 = 1; S2 = 2; S3 = 3   # 06–14, 14–22, 22–06

class OptimizeReq(BaseModel):
    date: date; shift: ShiftId
    p: int = Field(ge=1, le=200)            # units
    tau: float = Field(gt=0, le=30)         # coverage minutes
    robust: bool = True                     # use λ_upper (conformal) demand
    vuln: float | None = Field(default=None, ge=0, le=1)

class OptimizeRes(BaseModel):
    placement: dict[str, int]               # corridor_id -> units
    coverage_pct: float; exp_resp_min: float; gini: float
    basis: Literal["LEARNED+PRESCRIBED"] = "LEARNED+PRESCRIBED"   # honesty flag
    proposal: bool = True                    # HITL: not applied until /deployments
```

`schemas/common.py` carries `Problem` (RFC-7807) for all errors and `Corridor` (no person fields — enforced).

---

## 8. Data layer

**Contest (source of truth = artifacts).** `data/artifacts.py` loads, at lifespan:
`model.pkl`, `corridors` (from `forecast.parquet`/config), `tt_matrix.npy`, `forecast.parquet`, `staffing.parquet`, `allocation.parquet`, `allocation_summary.json`, `diversions.json`, `frames.pkl`, `metrics.json`. Reads are O(1) lookups/filters over in-memory frames.

**Production (one Postgres 17).**
- **PostGIS:** `corridors` (geometry EPSG:32643, centroid, zone), `road_graph` (for diversions).
- **TimescaleDB:** `incidents` hypertable (ts, corridor_id, type, tier) — append-only.
- **pgvector:** `sop_chunks` (embedding, text) for briefing/RAG.
- **Tables:** `forecasts`, `allocations`, `deployments` (HITL-published), `audit_log` (hash-chain), `voice_log`.
- `data/sql/` has `schema.sql` + a **seed-from-artifacts** migration so production starts from the same numbers the contest demoed. Producer-only writes; the API reads.

**Valkey:** result cache (§9) + pub/sub channel for SSE alerts.

---

## 9. Caching

- **Result cache** (`data/cache.py`): key = `sha256(endpoint + sorted params)`; value = orjson blob; TTL per resource (corridors long, forecast medium, optimize/simulate by-params). A `@cached(ttl)` decorator wraps service calls.
- **Precomputed frames:** `/frames` serves `frames.pkl` (90 frames) as Arrow — the replay needs zero recompute (the frontend just swaps a pointer).
- **Solve memoization:** identical `/optimize` params return the cached HiGHS solution; the expensive path runs once.
- Contest works without Valkey (in-process LRU fallback); production uses Valkey for cross-instance sharing.

---

## 10. AI layer

- **Gateway:** **LiteLLM** proxy = one OpenAI-compatible endpoint → Claude Sonnet/Haiku + Gemini Flash, with fallback chain, per-key budgets, Langfuse traces. Backend never hard-codes a provider.
- **Agent:** **Pydantic-AI** agent (`ai/agent.py`) with `base_url = LiteLLM`. Tools (`ai/tools.py`) exposed as **local MCP**: `forecast_tool`, `optimize_tool`, `divert_tool`, `rag_tool` — each calls the **same services** the REST routers use (no parallel logic).
- **Grounding** (`ai/grounding.py`): before returning, verify every numeric claim against the tool output / optimizer JSON; **block or flag ungrounded numbers**. The response carries a `sources[]` list (corridor/forecast/optimizer refs) — the frontend renders the plain "Sources" list.
- **`/chat`:** SSE token stream (sse-starlette). Tool-call steps surface as structured events the UI shows as a one-line "ran: forecast, optimize" note.
- **Template fallback:** no LLM key (contest/offline) → deterministic templated answers + briefings; response flagged `mode:"template"`. The system demos end-to-end with zero external calls.
- **HITL:** the agent **proposes** (e.g., a deployment) — it never calls `/deployments`. Applying is a separate human `POST`.

**Optional reactive layer (if the Jaipreeth severity/duration models are fused):** add `POST /incidents/{id}/severity` and `…/duration` reading event-level models — clearly separate from the LEARNED forecast. Marked optional; not required for the core.

---

## 11. Voice layer

Per `frontend/frontendPlan.md` §17 — **I/O adapters only, never auto-execute**.

- **`POST /voice/stt`** (`voice/stt.py`): receives audio (Opus/WAV) + `language` (`kn-IN`/`en-IN`) → **Sarvam Saaras** → `{transcript, confidence}`. The transcript goes back to the client to be **edited before send**; the backend does not act on raw speech.
- **`POST /voice/tts`** (`voice/tts.py`): receives **short templated text** (built server-side in `voice/scripts.py`, never raw model ramble for alerts) + locale → **Sarvam Bulbul** → audio stream. The identical text is returned for on-screen display + written to `voice_log`.
- **Spoken alerts:** `alerts_svc` emits the templated sentence; dedup (same corridor+tier within 15 min) and single-queue are enforced server-side so the client plays at most one.
- **Offline/contest:** flags off → endpoints return `503 voice_disabled`; the UI falls back to keyboard + `aria-live`.
- **Audit:** every STT/TTS/alert logs `{type, user_id, locale, text, sarvam_request_id, action_taken}` (§14).

---

## 12. Realtime (SSE)

- **`GET /stream/alerts`** via sse-starlette. Events: `incident.new {corridor, type, tier, ts}`, `alert.tier {…}`, `kpi.update {coverage, exp_resp, units, open}`.
- **Contest = dataset replay** (`alerts_svc`): a background task reads the provided incidents in time order (optionally accelerated) and publishes them — **dataset-only, no live feed**. Clearly labeled as replay.
- **Production:** Valkey pub/sub fed by the real ingestion (user's integration); the same SSE endpoint fans out. Heartbeat + reconnect-friendly; `Last-Event-ID` resume.
- Critical-tier events also trigger the templated spoken-alert path (§11) when the requesting client has it enabled.

---

## 13. Auth & RBAC

- **Keycloak OIDC**: verify JWT (`core/security.py`), extract role/rank. A `require_role(min)` dependency gates routers (operator < inspector < ACP < DCP < admin) — matches the route table (§7) and `frontendPlan.md` §10.
- **Server-enforced**, not just UI: write/HITL endpoints (`/deployments`, `/actions/*/approve`, `/bandobast/force`) reject under-privileged tokens.
- **Field allow-list:** the assistant tool-set is narrowed for the Field role (no optimize-publish from the field).
- **Contest:** `AUTH_MODE=mock` injects a single demo role so the offline build runs with no Keycloak.

---

## 14. Audit & trust

- **Hash-chain audit** (`core/audit.py`): every state change (publish deployment, approve/override, acknowledge, voice action) appends `{prev_hash, payload, ts, user, hash=sha256(prev+payload)}`. `GET /audit` returns entries + an integrity check. Tamper-evident — the BTP accountability story.
- **HITL everywhere:** proposals (`proposal:true`) require an explicit authenticated apply; the apply is what gets audited.
- **`GET /model-card`:** serves the model card + `metrics.json` (forecast vs baselines, PICP/PAI, coverage gains) + the "**predicts roads/junctions/corridors, never persons**" statement + DPDP note. Backs the frontend Transparency page.
- **Honesty in payloads:** `basis:"LEARNED+PRESCRIBED"`, `mode:"template|llm"`, `proposal:true` flags travel with responses so the UI can label them straight.

---

## 15. Performance & concurrency

Targets (match frontend): cached reads **< 50 ms**, `/optimize` **< 800 ms**, `/frames` Arrow **< 200 ms**.

- **Load once:** model/corridors/tt-matrix in `app.state` at lifespan.
- **Never block the event loop:** wrap every LightGBM/HiGHS/PuLP/sim call in `await run_in_threadpool(...)`.
- **Cache aggressively:** Valkey result cache + precomputed frames (§9).
- **orjson** responses; **Arrow** for big geo; `asyncpg` pool (prod).
- **Parallelize** independent sub-calls with `asyncio.gather`.
- **Warm + min-instances** (deploy): no cold start; SSE-capable service; HTTP/2.

---

## 16. Integration with `ml/` (the contract)

- **Never duplicate logic.** Services call `src.forecast`, `src.optimize`, `src.diversion`, `src.simulate`, `src.briefing`, and `backend.precompute` pure helpers.
- **Re-solve helpers** for interactive endpoints (`/optimize`, `/simulate`, `/inject-event`) live in `backend/precompute.py` (already unit-tested headlessly) — the routers wrap them in threadpool.
- **Frozen artifact contracts:** `forecast.parquet` schema (`corridor, date, shift, λ_point, λ_upper`) etc. are the boundary; if `ml/` changes them, `data/artifacts.py` + schemas update in one place.
- **`run_all.py` stays the producer:** `ml/run_all.py` regenerates artifacts; the backend consumes them. The backend does not train or write artifacts.

---

## 17. Config & secrets

`settings.py` (pydantic-settings) reads env: `ENV`, `AUTH_MODE`, feature flags `ENABLE_LLM/ENABLE_VOICE/ENABLE_VALKEY/ENABLE_DB`, `LITELLM_BASE_URL/KEY`, `SARVAM_KEY`, `DATABASE_URL`, `VALKEY_URL`, `KEYCLOAK_*`, `CORS_ORIGINS`, `ARTIFACTS_DIR`. `.env.example` documents all. **No secrets in code or logs**; flags default to **off** so the contest build runs fully offline.

---

## 18. Testing

- **Unit:** services with `ml/` mocked or real (aisehack); schema validation; cache keying; audit hash-chain; grounding rejects ungrounded numbers.
- **API/contract:** `httpx.AsyncClient` + `schemathesis` against the live OpenAPI — every endpoint typed correctly.
- **Smoke:** `/forecast`, `/optimize`, `/frames`, `/divert`, `/briefing` return sane shapes on the real artifacts.
- **Parity:** CI fails if the emitted OpenAPI drifts from what the frontend generates types against.
- **Offline:** full suite passes with all flags off (no LLM/voice/DB).

---

## 19. Observability

Structured JSON logs + request-id middleware; `/health` (live) + `/ready` (artifacts loaded, DB/cache reachable); Langfuse traces for LLM calls (token/cost/latency); slow-solve warnings. Errors → RFC-7807 problem+json (`core/errors.py`).

---

## 20. Build sequence (maps to frontend P-phases; `ml/` already built)

| Phase | Ship | Unblocks |
|---|---|---|
| **B0 Skeleton** | FastAPI app + `_bootstrap` + lifespan (load artifacts→state) + settings + orjson + error/log middleware + `/health` + OpenAPI; `GET /corridors /forecast /frames` (read artifacts) | frontend P0–P2 (fixtures → real) |
| **B1 Solve endpoints** | `POST /optimize` `/simulate` + `GET /staffing` (threadpool over `ml/`) + Valkey cache | P3 |
| **B2 Diversion** | `POST /divert` `/inject-event` | P4 |
| **B3 Realtime + HITL** | SSE `/stream/alerts` (dataset replay) + `/incidents/{id}/ack` + `/deployments` + `/actions/*/approve` + audit hash-chain | P4–P5 |
| **B4 Briefing + chat** | `GET /briefing` (template + LiteLLM) + `POST /chat` (Pydantic-AI + tools + grounding) | P5–P6 |
| **B5 Voice** | `POST /voice/stt` `/voice/tts` (Sarvam) + voice audit + spoken-alert scripts | P6 |
| **B6 RAG + transparency** | pgvector SOP RAG + `GET /model-card` + `GET /audit` | P7 |
| **B7 Auth + writes** | Keycloak OIDC + RBAC + `/bandobast/force` | P7–P8 |
| **B8 Postgres + harden** | migrate artifacts → PostGIS/Timescale/pgvector + observability + containerize | production |

**Contest (06-21) = B0–B4 (+B5 voice optional)**, offline/artifact-backed. B6–B8 = finale/production.

---

## 21. Deployment (cloud-agnostic — user wires GCP/AWS)

- **Container:** multi-stage Dockerfile; slim runtime needs `libgomp1` (LightGBM). `uvicorn` (or gunicorn+uvicorn workers) behind the platform's HTTP/2 ingress.
- **Service requirements:** supports **SSE / long-lived streaming**, **min-instances ≥ 1** (no cold start), autoscale. Postgres + Valkey = managed. **LiteLLM** as its own container/service.
- **Compose (dev):** `backend` · `postgres` (PostGIS+Timescale+pgvector) · `valkey` · `litellm` · (frontend). One command up.
- Cloud choice, region (Mumbai/NIC), and residency are the user's call — the artifact is a standard container + `.env`.

---

## 22. Open decisions

- **Backend env:** extend `aisehack` (fast, has ml deps) vs a dedicated backend venv that imports `ml/`. Default: aisehack + FastAPI stack for the contest.
- **Reactive layer:** fold in Jaipreeth severity/duration models as `/incidents/{id}/severity|duration`? (Optional; aligns with the proactive+reactive fusion discussion.)
- **SSE transport:** sse-starlette vs WebSocket — SSE is enough (one-way) and simpler/proxy-friendly.
- **Contest DB:** ship artifact-only (simplest, fully offline) and treat Postgres as a production-only concern.

---

## Sources / alignment

- `frontend/frontendPlan.md` (contracts §16, voice §17, routes §10).
- `docs/PRODUCTION_STACK.md` §0/§4/§9/§10 (locked stack, API contracts, low-latency, build phases).
- `ml/` core: `src/{forecast,optimize,diversion,simulate,briefing}.py` + `backend/precompute.py` + `ml/artifacts/*`.
```
