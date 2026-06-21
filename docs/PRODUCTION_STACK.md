# Praharī — Production Stack & AI-Native Build Guide

> Research-backed (4 deep web sweeps, 2026-06) plan to take Praharī from the Streamlit hackathon prototype → a **robust, BTP-adoptable, real-environment** system. **One locked pick per layer** (no alternatives clutter — only essential scale-up/fallback notes). `[UNVERIFIED]` = confirm before quoting in a deck.
>
> **✅ CURRENT STATE (2026-06-21):** `ml/` + `backend/` + `frontend/` are **all built + running** — Next.js 16 (Coinbase-style **light** UI, **no login**) over a FastAPI service thin over `ml/`, offline/dataset-only, integration verified end-to-end (all endpoints 200, map renders). **SHIPPED headline: LIVE real-event replay** — backend serves the real **8,173 ASTraM events** (`GET /events?date` + `GET /events/meta`; best_day 2024-03-07 = 250 events; corridor-mapped ~61.5%; **`veh_no` dropped = PII**); frontend replay clock streams them at real timestamps (auto-play 1×/4×/16× + manual scrub), live event map layer, **3 alert triggers**, live KPIs, **predicted-vs-actual hit-rate chip**, model-transparency panel off real `/model-card`. **Map = MapLibre + Carto Light raster** (+ OSM-raster + solid fallback, `frontend/lib/map-style.ts`); **21 corridors = real OSM road LineStrings** (`frontend/public/corridors.geojson` via Overpass). **Optional integrations are env flags, default OFF, with graceful fallback** (`PRAHARI_ENABLE_DB`, `PRAHARI_ENABLE_VALKEY`, `PRAHARI_ENABLE_LLM`, `PRAHARI_ENABLE_VOICE`, `PRAHARI_ENABLE_MAPPLS`) — not wired-on yet. **No auth/RBAC** (Keycloak/OIDC dropped). **Mappls deferred to finale** (Web Maps SDK needs paid Subscribe + domain-whitelist → friction; ALLOWED partner *service*, not a DQ — see corrected rule in framer 2 below). The framers below are the original pre-build framing (kept for the production roadmap); the contest UI is now Next.js, not Streamlit.
>
> **TWO HARD FRAMERS:**
> 1. **Deadline:** this full Next.js + FastAPI + AI-native build was originally scoped *bigger* than the old Streamlit MVP. The **base stack is now built**; remaining ~15h = wiring/polish/demo. This doc = the **finale (Jul 3) + production** roadmap for the optional layers on top.
> 2. **Contest rule (CORRECTED):** the DQ trigger is **external DATA used as model input = disqualification** (PS_analysis.md / PS2_research §139) — NOT the use of a partner service. The **Mappls partner *service* is ALLOWED** (PS2_research §27/§341); it was **deferred to finale** only for friction reasons (paid Subscribe + domain-whitelist), so the build uses **MapLibre raster** now. The model trains on the **provided dataset only**, always (see §2). LLM/voice = external *model* = allowed, with template fallback. *(Earlier framing said "Mappls live = disqualification" — that was an overstatement; the accurate rule is external DATA-as-input = DQ.)*

---

## 1. FINAL LOCKED STACK (one pick per layer)

| Layer | Locked pick |
|---|---|
| **Frontend** | **Next.js 16** (App Router, React 19, Turbopack) — UI + thin BFF over FastAPI, **zero ML/OR logic in Next** |
| **Map** | **Mappls Web SDK** — basemap + Traffic + Routing + Distance-Matrix + Isochrone + Geocode/eLoc + AVL (BTP's official partner, best-India, the adoption story) |
| **Geo viz** | **deck.gl** — GPU layers (risk hexes, staged units, diversion arcs). `[VERIFY]` deck.gl overlay on Mappls renderer; if blocked → **MapLibre renderer + Mappls *data* APIs** (deck.gl-safe, same partner story) |
| **Realtime** | **SSE** (sse-starlette) — dashboard push is one-way |
| **Backend** | **FastAPI in-process** — model in `lifespan`→`app.state`; blocking solve via `def`/`run_in_threadpool` |
| **MILP solver** | **HiGHS** (`highspy`) + always `timeLimit` + `warmStart` |
| **Database** | **one PostgreSQL 17** = PostGIS + TimescaleDB + pgvector |
| **Cache** | **Valkey** = result cache (in-process fallback when off) |
| **LLM gateway** | **LiteLLM proxy** — one OpenAI-compatible endpoint, multi-provider + fallback + key/budget/cost |
| **LLMs (behind LiteLLM)** | Claude **Sonnet 4.6** (default workhorse+vision), **Opus 4.8** (hard reasoning), **Haiku 4.5** (field/triage), **Gemini 2.5 Flash** (live CCTV video) — pinned **Vertex Mumbai / Bedrock ap-south-1** |
| **Agents** | **Pydantic AI** (`base_url`→LiteLLM; typed tools→auto-schema; built-in human-approval) + forecast/OR as **local MCP** |
| **RAG** | **pgvector** + tsvector BM25 + RRF + contextual-retrieval chunking + **enforced per-claim citations** |
| **Voice** | **Sarvam Saaras v3 (ASR) + Bulbul v3 (TTS)** (native Kannada/Hindi, streaming) — AI4Bharat IndicConformer self-host for sovereignty |
| **Deploy** | docker-compose → **AWS Mumbai ap-south-1** (pilot) → **MeghRaj / NIC** (govt prod, DPDP residency) |

> ### Hackathon build — full stack (per user: wire it all; login stays dropped)
> **Base (built):** Next.js 16 (Coinbase UI, opens direct, no auth) · FastAPI in-process · ml/ core (LightGBM + HiGHS/PuLP) · deck.gl + MapLibre · SSE · in-process cache.
> **Add on top (this decision):** **PostgreSQL** (PostGIS/Timescale/pgvector) · **Valkey** (result cache) · **LiteLLM proxy + Pydantic-AI + MCP** (real LLM briefing/chat) · **Sarvam** voice (Kannada ASR/TTS) · **Mappls live** APIs (finale only) · **AWS Mumbai / MeghRaj** deploy.
> **Removed (headache, low/zero demo value):** Prometheus/Grafana/Tempo/Loki/GlitchTip · Valhalla/Nominatim self-host · Langfuse + Ragas/DeepEval · Keycloak/OIDC/RBAC (login dropped) · Valkey Redis-Streams/arq/cron · Apache Arrow/GeoArrow/FlatGeobuf (plain JSON at 21 corridors) · Redpanda/Ray/Prefect.
>
> **⚠️ Non-negotiable contest rule (CORRECTED):** the **graded 06-21 submission stays dataset-only + offline** — train on the provided dataset only; **external DATA used as model input = disqualification** (PS_analysis.md / PS2_research §139). The **Mappls partner *service* itself is ALLOWED** (PS2_research §27/§341) — it was **deferred to finale** for friction reasons (paid Subscribe + domain-whitelist), so the graded build uses offline **MapLibre + Carto Light raster** + haversine `tt_matrix` (no Mappls service, no external data feeds). LLM + Sarvam are allowed (external *model* = tool, not dataset) with template fallback for the offline demo.
>
> **Priority (demo value):** 1) LiteLLM + real LLM (briefing/chat) → 2) Sarvam voice → 3) Postgres (data layer) + Valkey (cache) → 4) Mappls (finale only). Backend flips these on via flags: `PRAHARI_ENABLE_LLM`, `PRAHARI_ENABLE_VALKEY`, + new `PRAHARI_ENABLE_DB`, `PRAHARI_ENABLE_VOICE`, `MAPPLS_*`.

**Guardrail line (never break):** model trains on the **provided dataset only**; predict **roads/junctions/flow, NEVER persons**; **HITL on every action** (system proposes, human commits); all data + identity + LLM keys in-India.

---

## 2. ⚠️ HACKATHON-SAFE vs PRODUCTION (the practical split)

| Capability | HACKATHON-SAFE (dataset-only, offline) | PRODUCTION (live, post-contest) |
|---|---|---|
| Basemap | MapLibre + bundled/offline PMTiles | Mappls Web SDK |
| Routing / Matrix / Isochrone / Snap | **haversine ÷ assumed speed** (`travel_time.py`) | Mappls Routes / DistMatrix / Isochrone / Snap |
| Geocoding | n/a (corridor centroids in dataset) | Mappls Geocode/Autosuggest |
| Travel-time matrix (MEXCLP) | **haversine ÷ assumed speed** (already in `travel_time.py`) | Mappls Distance Matrix (traffic-aware) |
| Traffic | synthetic/simulated congestion | Mappls Traffic API |
| Incidents | provided ASTraM CSV only | ASTraM live feed |
| Unit GPS (AVL) | simulated unit movements | Mappls Mobility/InTouch SDK |
| CCTV/ANPR | mock | ASTraM (BTP internal; no public API → MoU) |
| LLM/AI | allowed (external **dataset** banned, not external **model**); template fallback for offline demo | LiteLLM proxy → Claude (default) / Gemini (video), pinned Mumbai |

**Contest = generate synthetic geometry + run offline self-host stack; reserve every live API + real dataset (Mappls, ASTraM, BMTC GTFS, OpenCity BTP CSVs) for production.** `[UNVERIFIED]` confirm exact "external dataset" wording before using even static OSM/OpenCity files in the contest.

---

## 3. FRONTEND (Next.js 16)

| Concern | Pick |
|---|---|
| Framework | **Next.js 16** (App Router, React 19, Turbopack) — UI + thin BFF over FastAPI |
| Map | **Mappls Web SDK** + **deck.gl** GPU layers (fallback: MapLibre renderer + Mappls data APIs) |
| Risk heatmap | **H3 + deck.gl H3HexagonLayer** (H3 computed in Python) |
| Markers / routes / coverage | ScatterplotLayer / ArcLayer+PathLayer / GeoJsonLayer (isochrones) |
| Realtime | **SSE via `EventSource`** ← FastAPI sse-starlette |
| Data fetching | **TanStack Query v5** (SSE → `setQueryData`) |
| Client state | **Zustand** (vanilla store writable from SSE handler) |
| AI chat | **Vercel AI SDK v6 `useChat`** + assistant-ui (streaming + inline generative UI) |
| Optimistic UI | React 19 `useOptimistic` / `useActionState` |
| UI kit | **shadcn/ui + Tailwind v4 + Radix** |
| Charts | **Recharts** |
| A11y/color | OKLCH + Wong/ColorBrewer/Viridis, redundant encoding (color+icon), WCAG 4.5:1 |
| Mobile/PWA (field officer) | **Serwist + IndexedDB + offline tiles (PMTiles/OPFS)** |
| Big-geo perf | PMTiles (basemap); plain JSON for 21 corridors (no binary transport needed) |

### 3.1 Next.js ↔ FastAPI (so Next isn't a redundant backend)
- **Rule:** FastAPI = brain (LightGBM/PuLP/diversion). **Next.js = UI + thin BFF, NO ML/OR logic.**
- **Maps:** MapLibre/deck.gl touch `window`/WebGL → `"use client"` + `next/dynamic(() => import('./Map'), {ssr:false})` (else SSR `window is not defined`). deck via `MapboxOverlay`.
- **Reads:** client → TanStack Query → FastAPI, same-origin via `next.config.ts` **rewrites** (`/api/py/:path* → http://FASTAPI/:path*`) → no CORS.
- **Writes/actions:** Next Route Handler forwards to FastAPI (FastAPI stays private behind the BFF). **No login/JWT — auth dropped**; app opens direct. *(If a tenant ever requires it, add JWT here — out of scope now.)*
- **AI chat:** AI SDK `useChat` ↔ `app/api/chat/route.ts` → **LiteLLM** (or stream from FastAPI).
- **Live SSE:** served by **FastAPI `/stream`** (Vercel functions can't host long-lived); Next `EventSource` via rewrite.
- **Deploy:** Next on Vercel (demo) + FastAPI on a box; **prod India-residency → self-host Next `output:'standalone'`** on AWS Mumbai/NIC (Vercel = no India region + can't host realtime).

---

## 4. BACKEND (FastAPI)

| Concern | Pick |
|---|---|
| Web | FastAPI 0.138 + Uvicorn + Pydantic 2.13 |
| Serving | **In-process** (model in `lifespan`→`app.state`; blocking solve via `def`/`run_in_threadpool`) |
| MILP solver | **HiGHS** (`pulp.HiGHS`, `timeLimit`, `warmStart`) |
| Live push | **SSE** (sse-starlette) |
| Database | **PostgreSQL 17 + PostGIS 3.6 + TimescaleDB 2.28 + pgvector 0.8** (one instance; contest uses `ml/artifacts/*`) |
| Geo type | `geometry` EPSG:32643 (UTM 43N) + GiST index |
| ORM | **SQLAlchemy 2.0 async + GeoAlchemy2 + asyncpg**; raw `text()` for Timescale hypertables |
| Cache | **Valkey** result cache (in-process fallback when off) |
| Rate limit | slowapi + nginx `limit_req` (optional) |
| Audit | append-only `audit_log` + SHA-256 hash-chain + PGAudit → WORM/SIEM |
| Packaging | docker-compose (multi-stage slim images; `libgomp1` for LightGBM; non-root) |

**Architecture:**
```text
Next.js 16 (Mappls/MapLibre + deck.gl, TanStack Query, Zustand, AI SDK v6)
   ⇄ REST (JSON, via next.config rewrite)   ⇄ FastAPI  /forecast /optimize /divert /incidents
   ⇄ SSE  /stream/alerts (incidents/KPI)    ⇄   lifespan → LightGBM + networkx → app.state
   ⇄ SSE  /chat  (AI tokens)                ⇄   blocking solve → run_in_threadpool · HiGHS(timeLimit,warmStart)
   AI → LiteLLM proxy → Claude/Gemini   ← Pydantic AI agents + local MCP tools (forecast/OR/RAG)
data:  ml/artifacts/* (contest)  →  ONE Postgres17 (PostGIS+Timescale+pgvector) (production) · Valkey result cache
tiles: PMTiles/MapLibre (offline)  →  Mappls (finale)
docker-compose: [next][api][postgres][valkey][nginx][litellm]
```
Rules: never raw `.solve()` in `async def`; always solver `timeLimit`; SSE/long-lived conns can't run on Vercel → self-host.

---

## 5. AI-NATIVE LAYER

**"AI-native" 2026 = proactive + agentic + grounded** (not a chatbot). Praharī = a conversational + proactive layer on ASTraM; **human approves every action**; scoped to roads/junctions/flow.

### Features (build order)
| # | Feature | Impact | Effort | Build |
|---|---|---|---|---|
| 1 | **Proactive anomaly / early-warning push** ("congestion forming on ORR → pre-position") | 🔥🔥🔥 | Med | ambient agent watches forecast stream → tiered alert |
| 2 | **Auto shift-briefing** (last shift + tonight's forecast + hotspots) | 🔥🔥🔥 | Low | scheduled/on-demand → LLM summary; kills paperwork |
| 3 | **NL→insight copilot** ("where's risk highest tonight?") + inline heatmap | 🔥🔥🔥 | Med | AI SDK `useChat` + forecast tool + `streamUI` |
| 4 | **NL→action: draft deployment order** (human approves) | 🔥🔥🔥 | Med | tool→MEXCLP→draft→HITL + audit + AI-vs-human attribution (Axon Draft One lesson) |
| 5 | **Voice field assistant** (Kannada/Hindi, push-to-talk) | 🔥🔥🔥 | Med-High | Sarvam STT→LLM→TTS |
| 6 | **RAG SOP/playbook Q&A, cited** | 🔥🔥 | Med | pgvector + contextual retrieval + enforced citations |
| 7 | **CCTV/image incident verification** (VLM) | 🔥🔥 | Med | Gemini (video) / Claude (frames) → cuts false dispatch |
| 8 | **Incident-report triage bot** | 🔥🔥 | Low-Med | LLM classify → route |

**"AI-native" MVP = #1+#2+#3+#4** (all leverage existing forecast+OR). Add #5 voice + #6 RAG for India adoption + grounding.

### LiteLLM gateway (the LLM backbone)
- **Why:** one OpenAI-compatible endpoint → swap/route across Claude, Gemini, local; **provider fallback**, key/budget/cost caps. App code stays provider-agnostic.
- **Wiring:** **Pydantic AI** sets `base_url` → LiteLLM; forecast/OR/RAG exposed as **local MCP** tools the agent calls. Routing: cheap/fast (Haiku/Gemini-Flash) for triage+field, Sonnet 4.6 default, Opus 4.8 for hard reasoning, Gemini for CCTV video.
- **Ops:** env already has LiteLLM management skills (`add-model`, `add-key`, `view-usage`…) → register models + per-feature keys/budgets there.
- **Contest:** keep a **deterministic template fallback** (no API) so the offline demo never blocks.

### Other AI components
- **RAG:** pgvector + tsvector BM25 + RRF; contextual-retrieval chunking; per-claim citations validated server-side.
- **Voice:** Sarvam Saaras v3 + Bulbul v3 (Kannada/Hindi); push-to-talk + VAD + barge-in; keep editable transcript for the dispatch log. AI4Bharat self-host for full sovereignty.
- **Vision:** Gemini (native CCTV video) + Claude Sonnet/Haiku (still-frame verdict JSON).

### Guardrails (gov/police "assist not decide") — non-negotiable
Answer only from retrieved context (else `INSUFFICIENT_CONTEXT`) · mandatory per-claim citations + server-side validate · groundedness gate before display · **HITL for ALL actions** (never auto-actuate signals/dispatch) · risk-tiered approval logged · confidence + abstention · topic rail (traffic-SOP only) · prompt-injection defense (retrieved docs = untrusted) · PII redaction (DPDP) · **full audit trail** (query+chunks+citations+model+version+officer decision) · data residency/self-host · "AI-generated — verify before acting" + override logged · **NEVER person-level/crime prediction** · AI-vs-human attribution on drafts. Map each → a NITI Aayog Responsible-AI principle in the gov proposal.

---

## 6. MAPS / GEO / DATA
- **Locked: Mappls / MapmyIndia** (India-native, **BTP/govt partner**, Rupee billing, residency-friendly): Web SDK, Traffic Flow, Routes, Distance Matrix (+predictive), Isochrone, Geocode/Autosuggest (landmark-aware = best India), Snap-to-road, Geofence, InTouch AVL. OAuth at `outpost.mappls.com`. Pricing `[UNVERIFIED]` → apisupport@mappls.com. (Google/Mapbox/TomTom/HERE exist as alternatives — not chosen.)
- **Offline fallback (contest + air-gap):** MapLibre (render) + PMTiles/tileserver-gl (tiles) + haversine `tt_matrix` (no routing engine) + corridor centroids (no geocode). $0 recurring, data never leaves premises.
- **Real-time reality:** no open public real-time traffic/incident feed for Bengaluru → live = Mappls or **ASTraM internal (no public API → MoU)**.
- **ASTraM = adoption keystone:** BTP already runs CCTV/ANPR + 15-min congestion alerts + incident bot + map engine. **Praharī's production path = a pre-positioning/dispatch intelligence module ON TOP of ASTraM**, not a feed rebuild.

---

## 7. ADOPTION & TRUST (so it isn't shelfware)
- **Plug into ASTraM / B-ATCS vocabulary** — complementary layer, not rival. Co-design with real BTP operators; pilot → prove ONE hard number → scale.
- **Alarm discipline** (#1 trust killer): target **<1 alert / 10 min** steady-state; every alert actionable; calm greyscale baseline, saturated color only for active alerts (ISA-101 / EEMUA-191).
- **Calibrated trust:** recommend, operator commits (never auto-dispatch); show *why* (top 2-3 drivers) + per-recommendation **confidence** + 1-tap override-with-reason (logged); show track-record/hit-rate.
- **Predict places/incidents/flow, NEVER persons** (EU AI Act bans individual risk-scoring; LAPD/Chicago shelved predictive policing). Say it loudly.
- **Field-officer adoption (TAM):** lead with usefulness *to the officer* (not surveillance); big touch targets, one-handed, offline-tolerant, voice; recruit a senior-officer champion.
- **Govt compliance (DPDP Act 2023):** data minimization, retention limits, §8 security safeguards (apply even under any law-enforcement exemption — a lawyer's call, don't assume), breach runbook, **data + LLM all in-India** (pgvector self-host, models via Vertex/Bedrock Mumbai). Audit everything.

---

## 8. Sequencing
1. **Now → 2026-06-21 (contest):** ✅ **DONE + SHIPPED** — Next.js 16 + FastAPI + `ml/` all built and running (dataset-only, offline, Coinbase light, no login), integration verified end-to-end. **Headline shipped: LIVE real-event replay** (real 8,173 ASTraM events streaming at real timestamps + replay clock + 3 alert triggers + predicted-vs-actual hit-rate) on a **MapLibre + Carto Light raster** map with **real OSM corridor road geometry**, plus a real-`/model-card` transparency panel. **Mappls deferred to finale** (allowed service, friction-deferred — build uses free MapLibre raster). *(Original guidance — "keep Streamlit, don't rebuild" — is superseded; the rebuild shipped.)* Remaining = polish + the mandatory live-demo link (offline, no external data).
2. **Finale (Jul 3) prep (if top-10):** thin slice of production — **Next.js 16 + Mappls/MapLibre + deck.gl reading the existing FastAPI** + 2 AI-native features (auto shift-briefing #2 + NL-insight copilot #3 via LiteLLM, grounded, template fallback). High wow, reuses everything.
3. **Post-selection / production:** full stack per §3–§6 — ASTraM MoU, Mappls live, LiteLLM multi-provider, Sarvam voice, MeghRaj/NIC deploy, guardrails + audit.

> **Confirm before any deck (`[UNVERIFIED]`):** Mappls pricing/free-tier; deck.gl-on-Mappls overlay; DPDP §17 exemption; BMTC GTFS-RT live; ASTraM API access; exact contest "external dataset" wording. Validate at source.

---

## 9. LOW-LATENCY — "snappy UX" tactics (website never feels slow)

**Latency budget (target, per interaction):**
| Interaction | Target | How |
|---|---|---|
| Map pan/zoom | <16 ms/frame (60fps) | deck.gl GPU layers; never re-fetch on pan |
| Replay frame switch | <50 ms | **precomputed `frames` in client memory** (Zustand); slider swaps pointer, no recompute |
| Forecast / hotspot load | <200 ms | served from cached `forecast.parquet` → API; TanStack Query cache; orjson |
| Optimize re-solve (slider/inject) | <500 ms | HiGHS on 21 nodes (~ms) + **Redis/Valkey cache** keyed by params; debounce slider 150 ms |
| AI first token (briefing/copilot) | <800 ms | LiteLLM stream + **Haiku 4.5 / Gemini Flash-Lite** for fast paths + prompt cache |
| SSE alert push | <100 ms | server pushes; client merges into TanStack cache |
| First page paint | <1 s | Next.js streaming SSR shell; map lazy `dynamic(ssr:false)` after shell |

**Top tactics (ranked by impact for this stack):**
1. **Precompute + cache the expensive stuff.** Forecast (`forecast.parquet`), per-(date,shift,p) frames (`frames.pkl`), and tt-matrix are computed offline → API just serves them. Live re-solve (inject-event, #units) only re-runs the tiny 21-node MEXCLP. → UI feels instant.
2. **Redis/Valkey result cache** for every `/optimize` + `/simulate`: key = `sha256(date,shift,p,tau,robust,vuln,demand_hash)`, TTL = shift length. Repeat asks = 0 ms compute.
3. **deck.gl GPU layers.** At 21 corridors plain JSON is fine — no binary transport needed. Memoize layers, update via data props, never re-fetch on pan.
4. **TanStack Query** `staleTime` + prefetch next shift; **SSE → `setQueryData`** so live updates don't refetch.
5. **FastAPI fast path:** `orjson` responses, `asyncpg` pooled, gzip/brotli, blocking ML/OR via `run_in_threadpool` (never block the loop), responses cached.
6. **Optimistic UI** (React 19 `useOptimistic`) on dispatch/ack/inject → instant feedback, reconcile on server reply.
7. **CDN in front of frontend + tiles** (static bundle + PMTiles HTTP-range) → edge-served, low RTT for Bengaluru.
8. **Kill cold-start:** keep **≥1 warm instance** (min-instances / min-capacity) on whatever GCP/AWS service you pick → no first-request lag.
9. **Debounce/coalesce** slider + map-driven re-solves (150 ms) so dragging doesn't fire 30 solves.
10. **Lazy-load** the map + heavy panels (Next dynamic import) → shell paints first, map hydrates after.

> Deploy is cloud-agnostic here (you'll use GCP or AWS, Mumbai region): **containerize with docker-compose**, run each service (Next, FastAPI, Postgres, Valkey, LiteLLM) as a container; pick any serverless-container or managed-container service that **supports SSE/long-lived streaming + has a Mumbai region + lets you set min-instances**; put a **CDN** in front of the frontend + tiles. That combination = fast deploy + low latency for Bengaluru users.

---

## 10. IMPLEMENTATION PLAN (build it)

### 10.1 Monorepo structure
**Four dirs** (`docs/ ml/ backend/ frontend/`) + infra config at root.
```
Round_2/                          # repo root
├── docs/                         # plans + research: PRODUCTION_STACK.md, FEATURE_ROADMAP.md, PS2*, MODEL_CARD, ...
├── ml/                           # model/OR CORE (the "brain") — EXISTING; imported as `src.*` (ml/ on sys.path)
│   ├── src/                      # data_prep, features, forecast, optimize, simulate, diversion, metrics, config
│   ├── artifacts/                # forecast.parquet, model.pkl, tt_matrix.npy, frames.pkl, diversions.json, metrics.json
│   ├── notebooks/  data/  configs/  outputs/  eda_image/
│   └── run_all.py  make_stubs.py  build_eda.py    # pipeline: forecast→optimize→divert→evaluate→precompute
├── backend/                      # SERVER-SIDE (Python, FastAPI only) — a package; imports ml via path bootstrap
│   ├── precompute.py             # frame builder + PURE re-solve helpers (FastAPI /frames /optimize /simulate use these)
│   └── main.py  routers/  ai/  schemas.py  cache.py  deps.py   # FastAPI service (TO BUILD §10.3) over ml/src
├── frontend/                     # CLIENT — Next.js 16 app AT ROOT (TO BUILD; full spec → frontend/frontendPlan.md)
│                                  #   app/ · components/{map,cards,charts,ai,controls,data} · lib/ · stores/  (dark command-center UI)
├── docker-compose.yml            # frontend · backend · postgres(PostGIS+Timescale+pgvector) · valkey · litellm · nginx
├── litellm.config.yaml           # LLM providers (Claude/Gemini) + routing + fallback + budgets
├── Dockerfile.*                  # multi-stage slim (backend needs libgomp1 for LightGBM)
└── requirements.txt
```
**Import rule:** `ml/` is the only source of model/OR logic. `backend/` adds `ml/` to `sys.path` (bootstrap) → `import src.*`, and is itself a package → `from backend import precompute`. `ml/run_all.py` calls `from backend import precompute` for the final frames step. `frontend/` imports nothing from Python — talks to `backend/` over REST+SSE (§10.2).

### 10.2 API contracts (FastAPI ⇄ Next.js)
**REST (JSON/orjson):**
| Method | Endpoint | In | Out | Feature |
|---|---|---|---|---|
| GET | `/corridors` | — | corridor geo (id, name, centroid, zone) | F10 |
| GET | `/forecast?date&shift` | — | `[{corridor_id, λ_point, λ_upper}]` | F1/F2 |
| GET | `/frames?date` | — | precomputed replay frames (JSON) | F11 |
| POST | `/optimize` | `{date,shift,p,tau,robust,vuln}` | `{placement, coverage_pct, exp_resp_min, gini}` | F3 |
| GET | `/staffing?date&shift` | — | `[{corridor_id, c_required, a, q}]` | F4 |
| POST | `/simulate` | `{placement,...}` | `{coverage,exp_resp, vs_baselines}` | F7 |
| POST | `/divert` | `{closed_corridor,src,dst}` | `{primary, alt, barricade, preempt}` | F5/F6 |
| POST | `/inject-event` | `{corridor, magnitude}` | re-solved `{placement,...,diversion}` | F13/F27 |
| GET | `/briefing?date&shift` | — | `{summary_text, orders[]}` (LiteLLM or template) | F19 |
| POST | `/chat` | messages | **streamed** tokens (SSE) | F20/F21 |
| GET | `/stream/alerts` | — | **SSE**: `incident.new`, `alert.tier`, `kpi.update` | F15/F22 |

**SSE events** (sse-starlette): `event: incident.new` `data:{corridor,severity,ts}` · `event: alert.tier` · `event: kpi.update`. Client `EventSource` → merge into TanStack cache + Zustand.

### 10.3 Build phases (finale/production; each maps to FEATURE_ROADMAP F-numbers)
| P | Phase | Build | Tools | Latency note | Features |
|---|---|---|---|---|---|
| 0 | Setup | monorepo + docker-compose (postgres+valkey+litellm) + envs | docker, pydantic-settings | — | — |
| 1 | **API over ml/src** | FastAPI lifespan loads model→`app.state`; routers wrap existing `forecast/optimize/diversion/simulate`; Valkey result cache; orjson; asyncpg pool | FastAPI, HiGHS, Valkey, orjson | precompute+cache solves | F1–F7 |
| 2 | **Next shell + map** | App Router shell; `Map.tsx` (dynamic ssr:false) Mappls/MapLibre + deck.gl (risk hex + units + arcs); TanStack Query + Zustand; next.config rewrites→api | Next 16, deck.gl, Mappls/MapLibre, H3 | lazy map, GPU layers | F10 |
| 3 | **Dashboard features** | replay (precomputed frames + slider), action cards, KPI strip, #units/τ/robust controls, inject-event, close-corridor | pydeck→deck.gl, Zustand | frames in memory; debounce re-solve | F11–F14 |
| 4 | **AI layer** | LiteLLM proxy (config providers+fallback+budgets) → Pydantic-AI agents; forecast/optimize/RAG as **local MCP** tools; `/briefing` + `/chat` (stream); template fallback | LiteLLM, Pydantic-AI, MCP, AI SDK v6 | Haiku/Flash fast path; stream | F19–F22 |
| 5 | **Realtime** | FastAPI `/stream/alerts` (sse-starlette) ← in-process events (dataset replay); Next `EventSource`→cache; proactive anomaly agent | sse-starlette, EventSource | <100ms push, coalesce | F15/F22 |
| 6 | **Bandobast + trust** | F27 force-calculator endpoint+UI; "why"/confidence/override on cards; audit log (hash-chain) | PuLP, Pydantic | cached | F27/F30/F31–F33/F36 |
| 7 | **Deploy** | containerize; deploy GCP/AWS Mumbai (min-instances, CDN, SSE-capable service) | docker | min-instances, CDN | deploy |
| 8 | **Polish + voice/RAG** | Sarvam voice, pgvector SOP-RAG, CCTV-VLM, model card/DPDP | Sarvam, pgvector, Gemini/Claude | — | F23–F26/F39 |

### 10.4 Per-component build notes
- **Backend (backend/):** one `lifespan` loads LightGBM + corridors + tt-matrix → `app.state` (load once, not per-request). Each router calls the EXISTING `ml/src` functions (no logic rewrite) + shares `backend/precompute.py` pure helpers. Wrap every blocking solve in `await run_in_threadpool(...)`. Cache via `cache.py` (Valkey, flag-gated). Responses `ORJSONResponse` — **plain JSON** (21 corridors; no Arrow/binary transport, per Removed list).
- **Frontend (frontend/, full spec in frontend/frontendPlan.md):** `Map.tsx` is the only heavy client component → `dynamic(() => import('@/components/Map'), {ssr:false})`. deck.gl layers driven by Zustand state; slider/inject update store → `useQuery`/`useMutation` to backend (debounced). `app/api/chat/route.ts` streams from LiteLLM (or proxies FastAPI `/chat`). `next.config.ts` rewrites `/api/py/:path* → http://backend:8000/:path*` (same-origin, no CORS).
- **AI (backend/ai/):** `litellm.config.yaml` registers Claude (Sonnet/Opus/Haiku) + Gemini Flash with **fallback chain** + per-key budgets; Pydantic-AI agent `base_url=LiteLLM`; tools = `forecast_tool`, `optimize_tool`, `rag_tool` exposed as **local MCP**; **grounding-verify** before returning; **template fallback** when no key (offline/contest).
- **Data:** one Postgres (PostGIS+Timescale+pgvector); incidents hypertable; corridors geometry (EPSG:32643); pgvector for SOP RAG. Cache hot reads in Valkey.

### 10.5 CI / deploy (cloud-agnostic — you wire GCP/AWS)
- **CI:** build multi-stage Docker images (`backend`, `frontend`) on push; run `ml` tests + backend smoke (`/forecast`, `/optimize`) + `next build`.
- **Deploy:** push images → your **GCP/AWS Mumbai** container service. Requirements for the service: **supports SSE/long-lived streaming**, **min-instances ≥1** (no cold start), **HTTP/2**, autoscale. Postgres + Valkey = managed (Mumbai). **CDN** in front of `frontend` static + tiles. LiteLLM as its own container/service.
- **Contest reminder (06-21):** Streamlit dropped — UI is **Next.js** ✅ built (offline/dataset-only; Mappls live = finale-only). Demo = the running Next.js app over FastAPI, plus `ml/run_all.py` outputs + `ml/outputs/` figures + a recorded walkthrough as backup. Old Streamlit demo archived at `docs/archieve/streamlit_dashboard.py.bak` (legacy fallback). The optional layers in this §10 (Postgres/Valkey/LLM/voice/Mappls) are the **finale/production** build.

### 10.6 What to build first (if time-boxed)
Finale thin-slice that reuses everything: **P1 (API over ml/src) → P2 (Next+map) → P3 (replay+cards+inject-event) → P4 (briefing + NL-copilot)** + deploy with min-instances + CDN. That's a fast, low-latency, production-feeling demo on top of the already-built ML/OR core. Add P5–P8 as time allows.

