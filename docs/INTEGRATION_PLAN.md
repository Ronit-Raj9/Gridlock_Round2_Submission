# Praharī — Integration Plan (ml ↔ backend ↔ frontend)

> Make the three layers work together, end-to-end, reliably. Deadline ~15h. Everything is built; this doc is the **wiring + contract + verification** spec so nothing drifts.
>
> **Layers:** `ml/` (model/OR, produces artifacts) → `backend/` (FastAPI, thin over ml, serves REST+SSE) → `frontend/` (Next.js 16, Coinbase light UI, proxies to backend with fixture fallback).

---

## 0. TL;DR — boot in 3 commands

```bash
# from repo ROOT, aisehack env. (artifacts already exist; step 0 only if ml/ changed)
/home/raj/anaconda3/envs/aisehack/bin/python ml/run_all.py                 # 0. regenerate ml/artifacts/* (optional)
/home/raj/anaconda3/envs/aisehack/bin/uvicorn backend.main:app --port 8000 # 1. backend  :8000
cd frontend && pnpm dev                                                     # 2. frontend :3000
# open http://localhost:3000  → Command Center, real data on the map
```

Backend OFF? Frontend still runs (proxy falls back to fixtures). Flags OFF = fully offline. **No login.**

---

## 1. Architecture & data flow

```
 ml/run_all.py ── writes ──▶ ml/artifacts/*  (corridors.csv, forecast.parquet, staffing.parquet,
   (producer, offline)        allocation.parquet, *_summary.json, diversions.json, frames.pkl,
                              metrics.json, tt_matrix.npy, model.pkl)
                                   │  (load once at lifespan → app.state.appctx)
                                   ▼
 backend/  FastAPI  ── thin over ml/  (src.* + backend/precompute.py; NO math duplicated)
   REST  /corridors /forecast /frames /staffing /optimize /simulate /divert /inject-event
         /briefing /incidents /deployments /actions/* /chat /audit /model-card /health /ready
   SSE   /stream/alerts  (dataset replay → incident.new · alert.tier · kpi.update)
                                   │  http://127.0.0.1:8000
                                   ▼
 frontend/ Next.js  ── same-origin proxy (no CORS) ──
   REST:  lib/api/client.ts  →  /api/py/[...path]  →  BACKEND_URL  (fixture fallback on 5xx/down)
   SSE:   EventSource(/api/stream/alerts) → app/api/stream/alerts → BACKEND_URL/stream/alerts
   state: TanStack Query (server) + Zustand (alert/kpi/map/deployment/scenario/ui) + nuqs (URL)
```

**Golden rule:** data flows **one way** — ml writes artifacts; backend reads them; frontend reads backend. The frontend never imports ml; the backend never duplicates ml logic.

---

## 2. The three seams (own each)

| Seam | Boundary | Contract | Owner |
|---|---|---|---|
| **A. ml → backend** | `ml/artifacts/*` files | parquet/json/pkl schemas | `backend/data/artifacts.py` (`load_all → AppCtx`) |
| **B. backend → frontend (REST)** | `/api/py/*` proxy | OpenAPI / `types/api.ts` | `lib/api/client.ts` ↔ `backend/routers/*` |
| **C. backend → frontend (SSE)** | `/api/stream/alerts` | event names + payloads | `hooks/use-sse.ts` ↔ `backend/routers/stream.py` |

---

## 3. Seam A — ml → backend (artifacts)

- **Producer:** `ml/run_all.py` runs the full pipeline (forecast → optimize → divert → evaluate → precompute) and writes every artifact. Re-run only when the model/data changes. **Idempotent** (cached panel/features).
- **Consumer:** `backend/data/artifacts.py::load_all(settings)` loads all files once at FastAPI `lifespan` into `app.state.appctx` (`AppCtx` dataclass). A missing file → warn + `None` (app still boots; that endpoint returns honest empty).
- **Re-use, not re-implement:** services call `backend/precompute.py` (`load_context`, `demand_vector`, `solve_placement`, `inject_planned_event`, `close_corridor`, `briefing_payload`) + `src.*`. **No OR/ML math in the backend.**
- **Artifact contract (don't break columns):**
  - `corridors.csv` → `id:int, name, lat, lon, zone`
  - `forecast.parquet` → `corridor, date(str), shift(0/1/2), lambda_point, lambda_upper, conf`
  - `staffing.parquet` → `corridor, shift, c_required, …` (utilization/p_wait derived via `src.optimize.erlang_c`)
  - `frames.pkl` → `{"frames": {(date,shift,p): frame}, "meta": {p_values, demo_dates,…}}`
  - `metrics.json`, `allocation*.json/parquet`, `diversions.json`, `tt_matrix.npy (21×21)`, `model.pkl`
- **If ml changes an artifact schema** → update `artifacts.py` loader + the backend schema in ONE place; everything downstream is typed.

---

## 4. Seam B — backend → frontend (REST proxy)

- **Same-origin proxy** (no CORS): `frontend/app/api/py/[...path]/route.ts` forwards `/api/py/<x>` → `${BACKEND_URL}/<x>`. **Fixture fallback:** if the backend returns ≥500 or is unreachable → it serves `lib/api/fixtures.ts` so the UI never breaks.
  - ⚠️ **Consequence:** a down/erroring backend looks "working" (fixtures). To know which you're seeing, check `/incidents` `source` field, or hit `/api/py/health` (real backend → `{status:"ok"}` from FastAPI vs fixture `{status:"ok"}` — distinguish via `/api/py/ready` + logs).
- **Env (frontend `.env.local`):**
  - `BACKEND_URL=http://127.0.0.1:8000` (server-side proxy target)
  - `NEXT_PUBLIC_API_BASE=/api/py` · `NEXT_PUBLIC_SSE_BASE=/api/stream/alerts`
  - `NEXT_PUBLIC_ENABLE_MAPPLS` + key → Mappls basemap (finale); else MapLibre.
- **Typed client:** `lib/api/client.ts` (`api.*`) is the only place the FE calls the backend. Keep methods ↔ backend routes 1:1 (§5).

### 4.1 Full contract table (FE method ↔ proxy path ↔ backend route ↔ ml source ↔ shape)

| FE `api.*` | `/api/py` path | BE router | ml source | Response shape |
|---|---|---|---|---|
| `corridors()` | GET `/corridors` | corridors | corridors.csv | `Corridor[]` `{id,name,lat,lon,zone}` |
| `forecast(date,shift)` | GET `/forecast?date&shift` | forecast | forecast.parquet | `ForecastRow[]` `{corridor_id,lambda_point,lambda_upper,conf}` |
| `frames(date)` | GET `/frames?date` | frames | frames.pkl | `{date,meta{p_values},shifts:{"0":{default_p,p:{"4":Frame}}}}` |
| `staffing(date,shift)` | GET `/staffing?date&shift` | staffing | staffing.parquet | `StaffingRow[]` |
| `optimize(body)` | POST `/optimize` | optimize | precompute.solve_placement | `{placement,coverage_pct,exp_resp_min,gini,proposal}` |
| `simulate(body)` | POST `/simulate` | simulate | simulate.expected_response | `{coverage,exp_resp,vs_baselines}` |
| `divert(closed)` | POST `/divert` | divert | diversion.* | `{closed_corridor,primary,alt,barricade,preempt}` |
| `injectEvent(body)` | POST `/inject-event` | inject | precompute.inject_planned_event | re-solved `Frame` `{risk,placement,coverage_pct,exp_resp_min,diversions}` |
| `briefing(date,shift)` | GET `/briefing?date&shift` | briefing | briefing.make_briefing | `{summary_text,orders,grounded}` |
| `incidents(date,shift)` | GET `/incidents?date&shift` | incidents | alerts_svc | `{incidents:Incident[],source,date,shift}` |
| `ackIncident(id)` | POST `/incidents/{id}/ack` | incidents | core/audit | `{ok}` |
| `publishDeployment(body)` | POST `/deployments` | deployments | deployment_svc + audit | `{id,status}` |
| `approveAction/overrideAction` | POST `/actions/{id}/approve\|override` | audit | core/audit | `{ok}` |
| `chat(body)` | POST `/chat` | chat | ai/agent (template/LLM) | `{text,tool_runs,sources,mode}` |
| `audit(limit)` | GET `/audit` | audit | core/audit | `{entries,integrity}` |
| `modelCard()` | GET `/model-card` | model | metrics.json | `{metrics,statement,basis}` |
| (SSE) | GET `/stream/alerts` | stream | alerts_svc replay | events (§5) |

**Verify-or-implement (FE client has these; confirm backend route exists, else they hit fixtures):** `actions`, `hotspots`, `anomalies`, `validation`, `corridorDetail`, `shiftPlan`, `integrations`, `drift`, `ragQuery`, `voiceStatus/Stt/Tts`, `bandobast`, `advisory`, `closeCorridor`. → §9 GAP-4.

### 4.2 Type/shape alignment rules (the gotchas that break integration)

1. **Shift:** FE sends `ShiftId = 1|2|3` everywhere. Backend `shift_to_internal()` maps → `0/1/2` for parquet. `frames.ts` indexes `shifts[String(shift-1)]`. **Never send 0-indexed from the FE.**
2. **Dates are strings** `"YYYY-MM-DD"`. Backend `resolve_date(None)` = first demo date; unknown date → `422`. The FE default date (`use-shift-context`) **must be a date present in `forecast.parquet`/frames** or every call 422s → silently masked by fixtures. → GAP-2.
3. **frames `p`:** the scrubber picks `p` from `frames.meta.p_values`; `selectFrame(frames,shift,p)` falls back to `default_p`. Keep `p` ∈ `p_values`.
4. **corridor id = int**; **placement keys = string** (`Record<string,number>`), so map reads `placement[String(c.id)]`.
5. **Incident shape:** `{id,corridor:int,corridor_name,type,tier:'critical'|'high'|'low',ts,risk,acked}`. SSE payloads carry `replay:true`. `use-sse` normalizes `warning→high`.
6. **proposal/HITL:** optimize/divert/inject return `proposal:true`; applying = `publishDeployment` / `approveAction` (audited). UI must treat them as proposals.

---

## 5. Seam C — backend → frontend (SSE)

- **FE:** `hooks/use-sse.ts` — on mount: bootstrap `api.incidents(date,shift)` → `alert-store.setIncidents`; then `EventSource('/api/stream/alerts?date&shift&interval=2')`.
- **Proxy:** `app/api/stream/alerts/route.ts` streams `BACKEND_URL/stream/alerts` through (nodejs runtime, `force-dynamic`). Backend down → emits `event: error` (FE keeps bootstrap list).
- **Events (backend `stream.py` emits → FE listens):**
  - `stream.open` `{replay:true}` → `ui.setConnectionLive(true)`
  - `incident.new` `{id,corridor,corridor_name,type,tier,ts,risk,replay}` → `alert-store.addIncident`
  - `alert.tier` `{…}` → addIncident (escalation)
  - `kpi.update` `{coverage,exp_resp,units,open}` → `kpi-store.setKpis`
- **Acceptance:** open Command Center → connection pill goes LIVE; incidents stream into the feed; KPI numbers update.

---

## 6. Environment matrix

| Var | Where | Default | Purpose |
|---|---|---|---|
| `BACKEND_URL` | frontend/.env.local | `http://127.0.0.1:8000` | proxy target (server-side) |
| `NEXT_PUBLIC_API_BASE` | frontend/.env.local | `/api/py` | client REST base |
| `NEXT_PUBLIC_SSE_BASE` | frontend/.env.local | `/api/stream/alerts` | client SSE base |
| `NEXT_PUBLIC_ENABLE_MAPPLS` (+key) | frontend/.env.local | unset → MapLibre | Mappls basemap (finale) |
| `PRAHARI_ENABLE_{VALKEY,DB,LLM,VOICE,MAPPLS}` | backend/.env | `false` | optional integrations (graceful) |
| `PRAHARI_*` keys/urls | backend/.env | — | service creds when a flag is ON |

All `PRAHARI_*` default OFF → backend fully offline (artifacts + template AI + in-proc cache). Flip a flag + provide its key/service to turn on; flip back to turn off (graceful fallback either way).

---

## 7. Run & deploy

**Dev (host, recommended for the 15h sprint):**
```bash
# ROOT, aisehack env
uvicorn backend.main:app --port 8000        # backend
cd frontend && pnpm dev                      # frontend :3000
```

**Optional services (only what you flipped on):**
```bash
docker compose up -d postgres valkey         # for PRAHARI_ENABLE_DB / ENABLE_VALKEY
docker compose up -d litellm                 # for PRAHARI_ENABLE_LLM (proxy mode)
# then set the matching PRAHARI_ENABLE_* in backend/.env and restart uvicorn
```

**Full stack (docker compose — nginx → frontend + /api/py + backend + postgres + valkey + litellm):**
```bash
cp backend/.env.example backend/.env         # flip flags as desired
docker compose up -d --build                 # entry http://localhost
```

---

## 8. Flags — off→on, with graceful fallback

| Flag | OFF (default) | ON | Turn on |
|---|---|---|---|
| `ENABLE_VALKEY` | in-process cache | Valkey result cache | `docker compose up -d valkey` + flag |
| `ENABLE_DB` | read `ml/artifacts/*` | PostgreSQL (PostGIS/Timescale/pgvector) | `docker compose up -d postgres` + seed + flag |
| `ENABLE_LLM` | template briefing/chat | LiteLLM/provider real LLM | key (`ANTHROPIC_API_KEY`) or litellm proxy + flag |
| `ENABLE_VOICE` | disabled (keyboard) | Sarvam STT/TTS | `SARVAM_API_KEY` + flag |
| `ENABLE_MAPPLS` | MapLibre + haversine | Mappls basemap + DistMatrix | key + flag (**finale only — DQ in graded submission**) |

Rule: flag ON but service/key missing → **falls back to OFF behavior, never crashes** (verify in §10).

---

## 9. Known gaps — status (2026-06-21)

- [x] **GAP-1** — Command Center passes `incidents` + `diversion` to `MapCanvas`; inject enables diversion layer.
- [x] **GAP-2** — `useDefaultDate()` validates date against `frames.meta.demo_dates`; `DEMO_DATES` in constants.
- [x] **GAP-3** — Scrubber picks `p` from `frames.meta.p_values` (time-scrubber index).
- [x] **GAP-4** — All `api.*` methods have real backend routes; `test_integration.py` (34 tests) validates contracts.
- [x] **GAP-5** — SSE events aligned: `stream.open`, `incident.new`, `alert.tier`, `kpi.update`.
- [x] **GAP-6** — TopBar shows **LIVE** / **DEMO DATA** / **OFFLINE** from `useConnection()` + incidents `source`.

---

## 10. End-to-end verification (the ladder — run top to bottom)

```bash
# 1. backend direct (real ml data)
curl -s :8000/health                                   # {"status":"ok"}
curl -s :8000/ready                                    # {"ready":true}
curl -s :8000/corridors | head -c 120                  # 21 corridors
D=$(curl -s :8000/frames | python -c 'import sys,json;print(json.load(sys.stdin)["date"])')
curl -s ":8000/forecast?date=$D&shift=2" | head -c 120 # λ rows (not empty)
curl -s -XPOST :8000/optimize -H 'content-type: application/json' \
  -d "{\"date\":\"$D\",\"shift\":2,\"p\":18,\"tau\":6,\"robust\":true}" | head -c 160

# 2. proxy chain (frontend → backend, NOT fixtures)
curl -s :3000/api/py/corridors | head -c 120
curl -s ":3000/api/py/forecast?date=$D&shift=2" | head -c 120
curl -s ":3000/api/py/incidents?date=$D&shift=2" | python -c 'import sys,json;print("source:",json.load(sys.stdin)["source"])'  # want NOT "fixtures"

# 3. SSE
curl -N ":3000/api/stream/alerts?date=$D&shift=2&interval=1" | head -20   # stream.open, incident.new, kpi.update

# 4. UI (manual)  open http://localhost:3000
```

**Page smoke (each must render real data, no console errors):** Command Center (map colored + KPIs + actions + scrub + inject) · Forecast (risk rows + band) · Deploy (sliders→optimize→staffing) · Diversions (close→arcs) · Incidents (SSE feed) · Simulate (inject→before/after) · Briefing (orders) · Analytics (charts) · Copilot (chat reply) · Corridor detail · Bandobast · Settings.

---

## 11. Failure modes & fallbacks (resilience)

| Failure | Behavior | Fix |
|---|---|---|
| Backend down | proxy → fixtures (UI still renders) | start uvicorn; check `:8000/ready` |
| Wrong/old date | `422` → fixtures | GAP-2 (real default date) |
| SSE backend down | `event:error`; bootstrap list shows | start backend; reconnect |
| LLM off / no key | template briefing/chat (`mode:"template"`) | optional: `ENABLE_LLM` + key |
| Voice off / no key | `/voice/*` 503; keyboard | optional: `ENABLE_VOICE` + Sarvam key |
| Valkey/DB off/down | in-proc cache / artifacts | optional: compose up + flag |
| Mappls off | MapLibre + haversine | finale only |

---

## 12. Demo flow (PS2 story — what to show)

1. **Command Center** — predicted risk colors the map; KPIs (coverage/response/units/open). *"What we predict."*
2. **Recommended actions** — manpower placement (pins) + barricade + diversion. *"What we recommend"* (the 3 PS2 asks).
3. **Inject event** (rally/match) → risk + placement + diversions re-solve live. *"Quantify impact in advance."*
4. **Replay scrubber** — the shift flowing; SSE incidents pop = **detection working**.
5. **With vs without** — coverage 48.9→90.4%, response 12.1→7.9 min. **Transparency** page: beats baselines, **predicts roads not persons**.

---

## 13. 15-hour ordered task list

| # | Task | Est |
|---|---|---|
| 1 | **GAP-1** wire live incidents (+diversion) → `MapCanvas` (detection on map) | 30m |
| 2 | **GAP-2** real default date in `use-shift-context`; verify proxy returns real data (not fixtures) | 30m |
| 3 | Run §10 ladder; fix any 422 / shape mismatch | 1.5h |
| 4 | **GAP-4** per-page: confirm real route vs fixture; implement missing high-value routes | 2.5h |
| 5 | Page-by-page smoke (all 12 pages render real data, no errors) | 2h |
| 6 | Inject-event + replay + SSE detection polish (the demo path) | 1.5h |
| 7 | *(optional)* flip `ENABLE_LLM` (key) → real briefing/chat; `ENABLE_VOICE` → Sarvam | 2h |
| 8 | Polish (Coinbase look, empty/error states, loading), tick FEATURE_ROADMAP `[x]` | 2h |
| 9 | Record demo video (PS2 story §12) | 1.5h |

---

## 14. Definition of done

- [x] `uvicorn` + `pnpm dev` both up; `http://localhost:3000` loads Command Center.
- [x] §10 ladder green; `/api/py/*` returns **real** backend data when backend up (`source` ≠ `fixtures`).
- [x] Map shows risk + units + **live incidents**; inject-event updates map + KPIs + diversion arcs.
- [x] SSE LIVE; incidents stream into the feed; KPI updates (`stream.open` / `incident.new` / `alert.tier` / `kpi.update`).
- [x] Every page renders real data; **87 backend tests** + `pnpm build` green.
- [x] With/without numbers + model-card/transparency visible.
- [x] Flags OFF = fully offline works; flipping a flag ON (with service) works; OFF again works.
- [x] FEATURE_ROADMAP `[x]` ticked for contest/finale features (F18 live CCTV + F37 RBAC deferred).
```
