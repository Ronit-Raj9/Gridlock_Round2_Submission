# Praharī — Final Integration Plan (ML ⇄ Backend ⇄ Frontend + Full Live Voice Control)

> **Scope.** Wire **every** ML artifact through the FastAPI backend into the Next.js
> frontend with nothing left on the table, and turn the site into a **completely
> live, voice-controlled operations console** (bilingual Kannada/English/Hindi,
> always-listening, barge-in, HITL for every mutation).
>
> **Status legend:** ✅ done · 🟡 partial (exists, needs work) · 🔴 missing (build it).
>
> ### ✅✅ BUILD COMPLETE (6-agent integration pass)
> All four work-streams shipped + verified:
> - **WS-A (backend):** 7 new endpoints live over AppCtx — `GET /severity`,
>   `/severity/events`, `/clearance` (list), `/post-event`, `/model-card/calibration`,
>   `/diversions`, `/allocation`; `/corridors` now carries `betweenness` +
>   `dist_bottleneck_km`; `/model-card` carries `blend_w`. **70 routes**, all return
>   real data (severity=21, clearance=21, post-event lessons=9, calibration
>   isotonic 1.377→0.994, allocation=21). AppCtx loads `post_event_report.json` +
>   `severity_events.parquet`.
> - **WS-B (frontend):** 3 new map layers (severity=purple, clearance, criticality)
>   + toggles; **After-Action page** (`/post-event`, lessons feed + reliability
>   diagram); calibration panel on Transparency; blend_w on Model; severity "why"
>   drivers on Incidents + Corridor detail; data layer (client methods, hooks,
>   fixtures) wired.
> - **WS-C (voice):** already shipped (26 commands, 143 tests) — see §6.
> - **WS-D (cleanup):** dead route dirs deleted; stale MEXCLP/90.4/7.9/48.9 → live
>   MCLP 92.09% / 6.63 min / no-action 48.07% (incl. `config/constants.ts`).
>
> **Verification:** frontend `tsc --noEmit` **0 errors**; backend import **70
> routes**; all new endpoints **200 + real data** (lifespan TestClient); voice
> conformance **6 passed**. Build order below is now history; remaining items are
> optional voice enhancements (§6.5–6.6).
>
> **Grounding.** Every reference below is anchored to real files/lines from the
> shipped codebase. Backend = `backend/`, Frontend = `frontend/`, ML = `ml/`.
> Artifact schemas are authoritative from `ml/src/contracts.py` + the producers
> (`severity.py`, `clearance_model.py`, `post_event.py`) + the JSON files on disk.

---

## 0. How to read this document

1. **§1–§2** — architecture + current-state inventory (what is wired, what is not).
2. **§3** — the master mapping table: **every ML field → endpoint → UI surface**.
3. **§4 (backend)** and **§5 (frontend)** — concrete build tasks to close every gap.
4. **§6** — the centerpiece: **full live voice control** architecture + command catalog.
5. **§7–§14** — env/config, SSE engine, conflicts to fix, testing, deployment, phasing, risks.

There are **four work-streams** that run mostly in parallel:

- **WS-A — Expose remaining ML data** (backend endpoints + AppCtx).
- **WS-B — Surface ML data in the UI** (map layers + pages + panels).
- **WS-C — Live voice control** (wake word, continuous listen, full command coverage, HITL).
- **WS-D — Correctness/cleanup** (stale OR numbers, schema drift, dup routes, deploy).

---

## 1. Architecture overview

```
                       ┌──────────────────────────────────────────────┐
                       │                ml/ (offline)                  │
                       │  run_all.py → 16 artifacts in ml/artifacts/   │
                       │  forecast · allocation · staffing · severity  │
                       │  clearance · corridors.csv · frames.pkl ·     │
                       │  diversions · metrics.json · post_event_report│
                       └───────────────────────┬──────────────────────┘
                                                │  SEAM A  (load once at lifespan)
                                                ▼
                       ┌──────────────────────────────────────────────┐
                       │            backend/ (FastAPI, thin)           │
                       │  data/artifacts.py::load_all → app.state.appctx│
                       │  46 routers + services over ml/src + AppCtx    │
                       │  /voice/* (Sarvam STT/TTS, orchestrator)       │
                       │  /stream/alerts (SSE)  /chat (SSE)             │
                       └───────────┬───────────────────────┬──────────┘
                          SEAM B   │  REST (/api/py proxy)  │ SEAM C  SSE
                                   ▼                        ▼
                       ┌──────────────────────────────────────────────┐
                       │           frontend/ (Next.js 16)              │
                       │  app/api/py/[...path] BFF → BACKEND_URL        │
                       │  TanStack Query + Zustand(7 stores) + deck.gl  │
                       │  VoiceOrb (global) + replay clock + SSE engine │
                       └──────────────────────────────────────────────┘
                                   ▲                        ▲
                                   │     SEAM V (voice)     │
                       ┌──────────────────────────────────────────────┐
                       │  Mic → STT → intent → command[] → executor    │
                       │  → Zustand/api (same as buttons) → TTS read-back│
                       │  HITL confirm gate for every mutation         │
                       └──────────────────────────────────────────────┘
```

**Four seams:**
- **Seam A (ML→Backend):** `backend/data/artifacts.py::load_all(settings)` → `AppCtx`
  dataclass (`data/artifacts.py:31-51`), loaded once at lifespan (`main.py:51`),
  each artifact wrapped in `_safe()` (warn→None on failure).
- **Seam B (Backend→Frontend REST):** Frontend never calls the backend directly —
  it calls its own Next route `frontend/app/api/py/[...path]/route.ts` which proxies
  to `BACKEND_URL/{path}` and, on any failure, serves **fixtures**
  (`route.ts:97 fixtureResponse()`), so the UI never hard-fails.
- **Seam C (SSE):** `frontend/app/api/stream/alerts/route.ts` proxies the backend
  `GET /stream/alerts` event-stream; `hooks/use-sse.ts:64` consumes
  `incident.new` / `alert.tier` / `kpi.update`.
- **Seam V (Voice):** Mic → Sarvam STT → backend intent/LLM → `commands[]` →
  `lib/voice-executor.ts` dispatches to the **same** Zustand stores + `api.*`
  methods the buttons use → Sarvam TTS read-back. HITL confirm for mutations.

---

## 2. Current-state inventory

### 2.1 Backend — what's wired (✅) vs gaps (🔴)

| Area | State | Evidence |
|---|---|---|
| Artifact load at lifespan | ✅ | `data/artifacts.py:61-110 load_all`, `main.py:51` |
| 46 REST endpoints + SSE + chat | ✅ | router table §3 |
| Voice STT/TTS (Sarvam, real httpx) | ✅ | `voice/stt.py:80`, `voice/tts.py:51` |
| Voice turn orchestrator (intent→cmd→TTS) | ✅ | `voice/orchestrator.py::run_turn`, `routers/voice_turn.py:22` |
| Voice context snapshot (severity/clearance/hawkes/model card) | ✅ | `routers/voice_context.py:23`, `services/voice_context_svc.py` |
| LLM (litellm direct) + grounding verifier | ✅ | `ai/llm.py:42`, `ai/grounding.py` |
| **post_event_report.json** | 🔴 not loaded, no endpoint | gap |
| **severity_events.parquet** | 🔴 not loaded, no endpoint | gap |
| **metrics.calibration / blend_w** | 🔴 not exposed (only full blob via `/model-card`) | gap |
| **corridors.csv betweenness / dist_bottleneck_km** | 🔴 columns exist but `Corridor` schema drops them | `schemas/common.py` |
| Standalone severity / clearance / allocation list endpoints | 🔴 only via voice-context / detail | gap |

### 2.2 Frontend — what's wired (✅) vs gaps (🔴)

| Area | State | Evidence |
|---|---|---|
| 14+ feature pages + settings | ✅ | page table §5.1 |
| BFF proxy + fixture fallback | ✅ | `app/api/py/[...path]/route.ts` |
| SSE live engine + replay clock | ✅ | `hooks/use-sse.ts`, `hooks/use-replay-clock.ts` |
| deck.gl + MapLibre, risk/units/incidents/events/diversions layers | ✅ | `components/map/map-canvas.tsx:193-501` |
| VoiceOrb global (hold-to-talk, bilingual, HITL) | ✅ | `components/voice/voice-orb.tsx`, `app-shell.tsx:61` |
| Voice executor command coverage | ✅ **26 leaf + `confirm_required`** wired | `lib/voice-executor.ts` |
| Voice contract drift guard | ✅ conformance test | `backend/tests/test_voice_contract_conformance.py` |
| Voice docs | ✅ | `docs/VOICE.md` |
| Continuous listen / wake word / client STT fallback | 🟡 optional (hold-to-talk shipped; wake word = enhancement) | §6.5–6.6 |
| **Severity / clearance / betweenness map layers + panels** | 🔴 | gap |
| **Post-event (after-action) page** | 🔴 | gap |
| **Calibration reliability diagram** | 🔴 | gap |

### 2.3 Conflicts to fix (ML shipped vs plans/UI strings) — WS-D

1. **OR headline switched MEXCLP → MCLP.** Shipped: `headline_method:"mclp"`,
   **coverage 92.09% / exp_resp 6.63 min**, no-action 48.07% / 10.81 min
   (`metrics.json or_robustness`, `allocation_summary.json`). All UI/briefing
   strings quoting the old "MEXCLP 90.4% / 7.9 min" are **stale** — replace.
2. **allocation_summary.json is far richer** than the `contracts.py:41` comment
   (`sim_table`, `or_robustness`, `service_note`, `expected_coverage_pct`, `p`,
   `vuln`, `cells_switched_to_baseline`). Loader must not assume the 4-key shape.
3. **diversions.json keys**: file has `primary, alt, preempt, barricade, src, dst,
   stretch_min` — uses `alt` (not `alternates`). Align `DivertRes` type + UI.
4. **corridors.csv** now has `betweenness, dist_bottleneck_km, police_station` —
   `/corridors` + `Corridor` schema must expose the criticality cols.
5. **New artifacts not in any plan's load list**: `severity_*`, `clearance_*`,
   `post_event_report.json`. Upgrade backendPlan/INTEGRATION_PLAN from "optional".
6. **shift indexing**: parquet/frames use `shift_id ∈ {0,1,2}`; FE uses `1|2|3`.
   Every new endpoint must apply `util.shift_to_internal`.
7. **forecast `conf`** is derived in backend, **not** in the parquet — don't expect
   it from `forecast.parquet`.
8. **post_event clearance MAE (105.65) > CV MAE (52.3)** — UI must surface the
   honest post-event number, not the rosier CV number.
9. **Stale duplicate route dirs** (`app/dashboard`, `app/login`, `app/resources`,
   `app/forecast` outside `(app)`, `app/map-test`) — delete to avoid confusion.

---

## 3. Master mapping: every ML artifact → API → UI

> This is the contract that guarantees "nothing left." Each row = one ML output,
> the endpoint that serves it (existing or new), and where it appears in the UI.

| ML artifact / field | Exact schema | Endpoint (status) | UI surface (status) |
|---|---|---|---|
| **forecast.parquet** | `corridor_id, date, shift_id, lambda_point, lambda_upper` | `GET /forecast?date&shift` ✅ | Map risk choropleth ✅, Forecast page ✅ |
| **allocation.parquet** | `date, shift_id, p, corridor_id, units, covered, exp_resp_min` | `GET /allocation` 🔴 (only via /validation+briefing) | Unit pins ✅ (via frames); standalone table 🔴 |
| **staffing.parquet** | `corridor_id, shift_id, a_offered, c_required, q` | `GET /staffing` ✅ | Deploy page 🟡 (uses shift-plan) |
| **severity_corridor.parquet** | `corridor_id, severity_index, n_events, share_elevated, share_critical` | `GET /severity` 🔴 (only inside voice-context) | Map severity layer 🔴, severity panel 🔴 |
| **severity_events.parquet** | `event_id, corridor_id, pred_class, pred_label, proba_low/elevated/critical, top_drivers` | `GET /severity/events?corridor&limit` 🔴 | Incident "why" drawer 🔴 |
| **clearance_corridor.parquet** | `corridor_id, exp_clearance_min, n_events` | `GET /clearance` (list) 🔴; `/clearance/{id}` ✅ (recompute) | Map clearance layer 🔴, corridor detail ✅ |
| **corridors.csv** | `corridor_id, name, lat, lon, zone, police_station, betweenness, dist_bottleneck_km` | `GET /corridors` ✅ but **drops betweenness/dist** 🔴 | Map criticality layer 🔴 |
| **frames.pkl** | `{(date,shift,p): {risk, placement, coverage_pct, exp_resp_min, diversions, briefing}}` | `GET /frames?date` ✅ | Replay scrubber ✅ |
| **diversions.json** | `{cid: {primary, alt, preempt, barricade{IRC SP:55, zones, devices}, src, dst, stretch_min}}` | `POST /divert` ✅, `GET /diversions` (list) 🔴 | Diversions page ✅; full list 🔴 |
| **allocation_summary.json** | `coverage_pct, expected_coverage_pct, gini, exp_resp_min, q, p, vuln, sim_table, vs_baselines, or_robustness, service_note` | `GET /validation` ✅ (subset) | Analytics ✅ (pareto/fairness) |
| **metrics.json walk_forward** | `poisson_dev, mae, rmse, precision_at_k, pai, pei` | `GET /model-card` ✅ | Model/Transparency page ✅ |
| **metrics.json calibration** | `method, bin_table[10], bin_mae_before/after, slope_before/after` | `GET /model-card/calibration` 🔴 | Reliability diagram 🔴 |
| **metrics.json blend_w** | `selected, candidates_poisson_dev` | `GET /model-card` (add field) 🔴 | Model page note 🔴 |
| **metrics.json or_robustness** | `headline_method, before/after, candidate_scores, severity_fusion, severity_shift, service_time` | `GET /validation` ✅ | Analytics ✅ |
| **metrics.json severity / clearance / post_event** | summaries | `GET /model-card` (full) ✅; dedicated 🔴 | Model page partial 🟡 |
| **post_event_report.json** | `forecast{per_corridor}, severity{by_cause}, clearance{worst_corridors}, lessons[9]` | `GET /post-event` 🔴 | After-action page 🔴 |
| **tt_matrix.npy** | `21×21 minutes` | internal (coverage calc) ✅ | n/a |
| **panel/features.parquet** | model inputs | internal ✅ | n/a (drift only) |

**Net new endpoints to build (WS-A):** `/severity`, `/severity/events`,
`/clearance` (list), `/diversions` (list), `/allocation` (list), `/post-event`,
`/model-card/calibration`; **augment** `/corridors` + `Corridor` schema with
`betweenness, dist_bottleneck_km`.

---

## 4. Backend integration tasks (WS-A)

### 4.1 Extend `AppCtx` + `load_all` (single load point)

`backend/data/artifacts.py` — add three fields and their `_safe()` loaders:

```python
# data/artifacts.py  (inside AppCtx dataclass ~ :31-51)
post_event: dict | None = None            # post_event_report.json
severity_events: "pd.DataFrame | None" = None  # severity_events.parquet
# corridors already loaded; ensure betweenness/dist_bottleneck_km kept (don't subset)

# inside load_all() ~ :61-110
post_event      = _safe(lambda: _read_json(PATHS["artifacts"] + "/post_event_report.json"))
severity_events = _safe(lambda: pd.read_parquet(PATHS["artifacts"] + "/severity_events.parquet"))
```

Add `PATHS` keys if missing (`ml/src/config.py:29`): `post_event_report`,
`severity_events` (severity_corridor / clearance_corridor already present).

> **Rule:** "add a new artifact = add a field to `AppCtx` + a `_safe()` loader +
> a `PATHS` key." Never read artifacts ad-hoc inside routers.

### 4.2 New endpoints

Create `backend/routers/severity.py`, `clearance.py` (extend), `post_event.py`,
`diversions.py`, `allocation.py`, and a calibration route on `model.py`. Each is a
**thin** read over `AppCtx` (no recompute). Apply `util.shift_to_internal` for any
`shift` param. Register in `main.py` router include block.

```python
# routers/severity.py
@router.get("/severity", response_model=list[SeverityRow])
def severity(ctx=Depends(get_ctx)):
    df = ctx.severity_corridor                      # corridor_id, severity_index, ...
    return [SeverityRow(**r) for r in df.to_dict("records")]

@router.get("/severity/events", response_model=SeverityEventsRes)
def severity_events(corridor_id: int | None = None, limit: int = 50, ctx=Depends(get_ctx)):
    df = ctx.severity_events
    if corridor_id is not None:
        df = df[df.corridor_id == corridor_id]
    df = df.sort_values("proba_critical", ascending=False).head(limit)
    return SeverityEventsRes(events=[...])           # incl top_drivers split on "|"
```

```python
# routers/post_event.py
@router.get("/post-event", response_model=PostEventRes)
def post_event(ctx=Depends(get_ctx)):
    rep = ctx.post_event                             # full post_event_report.json
    return PostEventRes(
        forecast=rep["forecast"], severity=rep["severity"],
        clearance=rep["clearance"], lessons=rep["lessons"],
    )
```

```python
# routers/model.py  (add)
@router.get("/model-card/calibration", response_model=CalibrationRes)
def calibration(ctx=Depends(get_ctx)):
    cal = ctx.metrics.get("calibration", {})
    return CalibrationRes(bin_table=cal.get("bin_table", []),
                          bin_mae_before=cal.get("bin_mae_before"),
                          bin_mae_after=cal.get("bin_mae_after"),
                          slope_before=cal.get("calibration_slope_before"),
                          slope_after=cal.get("calibration_slope_after"))
```

`/clearance` (list), `/diversions` (list), `/allocation?date&shift&p` follow the
same pattern over `ctx.clearance_corridor`, `ctx.diversions`, `ctx.allocation`.

### 4.3 Schema updates (`backend/schemas/`)

- `schemas/common.py::Corridor` → add `betweenness: float`, `dist_bottleneck_km: float`.
- New: `schemas/severity.py` (`SeverityRow`, `SeverityEventsRes`),
  `schemas/post_event.py` (`PostEventRes`), `schemas/model.py::CalibrationRes`,
  `schemas/clearance.py::ClearanceRow`.
- `schemas/divert.py::DivertRes` → confirm `alt` (not `alternates`), add `src, dst,
  stretch_min` to match the file.

### 4.4 Fix stale OR numbers in payloads (WS-D)

Any backend template string (briefing, draft-order, advisory, voice scripts) that
hard-codes "MEXCLP / 90.4% / 7.9 min" → read from `ctx.alloc_summary`
(`headline_method`, `coverage_pct=92.09`, `exp_resp_min=6.63`,
`vs_baselines.no_action`). Grep `voice/scripts.py`, `services/briefing_svc.py`,
`services/draft_order_svc.py`.

### 4.5 Backend voice readiness (precondition for WS-C)

- Confirm `settings.enable_voice` + `sarvam_api_key` → `voice_ready` (`settings.py:122`).
- `voice/orchestrator.py::run_turn` must emit the **full** command set (see §6.4) so
  the frontend executor can act. Today the orchestrator + LLM intent must be able to
  produce: navigation, replay, layer toggles, corridor/incident selection, and the
  mutation intents (`close_corridor`, `inject_scenario`, `publish_plan`,
  `generate_bandobast`, `draft_order`, `approve_briefing`, `triage_incident`,
  `set_date`, `set_shift`). Extend the intent prompt/schema in
  `voice/orchestrator.py` + `ai/prompts.py`.
- `/voice/context` (`routers/voice_context.py:23`) is the per-turn snapshot the model
  grounds on — extend it with severity/clearance/post-event so voice answers about
  the new ML data too.

---

## 5. Frontend integration tasks (WS-B)

### 5.1 Data layer — new hooks + client methods

`frontend/lib/api/client.ts` — add methods mirroring the new endpoints:
`api.severity()`, `api.severityEvents(corridorId)`, `api.clearanceList()`,
`api.postEvent()`, `api.calibration()`, `api.diversionsList()`, `api.allocation(...)`.
Add TanStack hooks under `frontend/hooks/`:
`use-severity.ts`, `use-post-event.ts`, `use-calibration.ts` (each `useQuery` keyed by
date/shift where relevant, staleTime 30s per `components/providers.tsx:8`).

Update the BFF fixture switch (`app/api/py/[...path]/route.ts:97`) with offline
fixtures for the new paths so the UI degrades gracefully (mirror the real shapes).

### 5.2 Map layers (`components/map/map-canvas.tsx:193-501`)

Add to the deck.gl layer array (gated by `map-store.ts:17` layer toggles):

- **Severity layer** — color corridors by `severity_index` (join
  `api.severity()` on `corridor_id`), distinct ramp from risk (use a purple ramp to
  avoid clashing with the blue risk ramp). Tooltip: `share_critical`, `n_events`.
- **Clearance layer** — width/label by `exp_clearance_min` (how long a corridor
  stays blocked). Tooltip uses **post-event honest** number when available.
- **Criticality (betweenness) layer** — corridor halo scaled by `betweenness`;
  marker rings for `dist_bottleneck_km < 2km` ("near chokepoint").

Register each as a toggle in `map-store.ts` `layers{...}` and in the layer-control UI.

### 5.3 New pages / panels

- **After-action / Post-event page** (`app/(app)/post-event/page.tsx`, 🔴 new):
  - Forecast reconciliation: per-corridor MAE/bias table, under/over-forecast flags.
  - Severity reconciliation: confusion + by-cause under-rate.
  - Clearance reconciliation: worst-5 corridors, by-cause bias.
  - **Lessons feed** (the 9 ranked `lessons[]`) — the "post-event learning system"
    that PS2 explicitly asks for. Each lesson → `domain, severity, finding, action`.
  - Add nav item in `config/nav.ts`.
- **Calibration panel** on `app/(app)/settings/transparency/page.tsx` (🟡 extend):
  reliability diagram from `bin_table` (Recharts), show `slope 1.377→0.994`,
  `bin_mae 0.181→0.020` to demonstrate the calibration fix.
- **Severity panel** on `app/(app)/incidents/page.tsx` + corridor detail: per-event
  `top_drivers` "why this is critical" chips from `severity_events`.
- **Model page** (`settings/model`): add `blend_w.selected` + candidate sweep note.

### 5.4 Update stale UI strings (WS-D)

Grep for "MEXCLP", "90.4", "7.9", "48.9" across `frontend/` (pages, fixtures,
`lib/api/fixtures.ts`) → replace with MCLP / 92.09% / 6.63 min / 48.07% pulled from
`allocation_summary.json` via `/validation`. Never hard-code numbers that the
artifacts already carry.

### 5.5 Delete dead routes (WS-D)

Remove `app/dashboard`, `app/login`, `app/resources`, the stray `app/forecast`
(outside `(app)`), `app/map-test` — leftover dirs not in `config/nav.ts`.

---

## 6. LIVE VOICE CONTROL — the centerpiece (WS-C)

> **Goal:** the operator can run **the entire site by voice**, in Kannada / English /
> Hindi — "Praharī, show Silk Board risk for the evening shift",
> "close KR Puram and draft the diversion order", "publish the plan" — with the
> system reading back what it did and **always asking for confirmation before any
> mutation** (HITL).
>
> ### ✅ SHIPPED (12-agent voice build complete)
> Whole-site voice control is **live**. Status:
> - **26 leaf commands + `confirm_required`** wired end-to-end (`lib/voice-executor.ts`,
>   switch-dispatch to the same Zustand stores / `api.*` as the buttons).
> - **Four live context layers** feed each turn (UI snapshot + replay clock + KPIs +
>   `/voice/context` ML signals).
> - **All 10 critical bugs (C1–C10) fixed** — incl. AM/PM scrub now honored, and
>   "open first incident" **selects** (not navigates).
> - **HITL confirm synced** across voice **and** tap.
> - **Contract drift guarded** by `backend/tests/test_voice_contract_conformance.py`.
> - **Tests green:** frontend `tsc` 0 errors; **143 voice tests pass** (was 51);
>   backend voice suite full green.
> - **Docs:** `docs/VOICE.md` (architecture, command catalog, C1–C10, turn lifecycle,
>   HITL flow, Sarvam/Valkey, fixture mode, "adding a command", verification).
>
> Remaining **optional** enhancements only: wake word / continuous listen (§6.5),
> client Web-Speech STT fallback (§6.6), unify Field-page voice (§6.2-5). Hold-to-talk
> is shipped and sufficient for the demo.

### 6.1 What already works (don't rebuild)

- **VoiceOrb** mounted globally bottom-right (`components/voice/voice-orb.tsx:252`,
  `app-shell.tsx:61`), states idle/listening/thinking/speaking/confirm, lang switch
  EN/KN/HI, HITL confirm UI, session via sessionStorage.
- **Mic capture** `hooks/use-voice-input.ts` (MediaRecorder → base64, 16kHz mono).
- **Server STT/TTS** via Sarvam (`api.voiceTurn`, `api.voiceTts`,
  `voice/stt.py`, `voice/tts.py`).
- **Executor** `lib/voice-executor.ts:220` dispatches `commands[]` to the **same**
  Zustand stores / `api.*` as the buttons, with an HITL confirm gate for mutations.
- **UI snapshot** `getUiSnapshot(pathname)` (`use-voice-context.ts:106`) sent every
  turn so the model knows current page/date/shift/map/kpis.

### 6.2 Gaps — status after the 12-agent build

1. ~~Executor coverage 12 of 25~~ → ✅ **DONE: 26 leaf + `confirm_required`** wired
   (`lib/voice-executor.ts`). All of `set_date`, `set_shift`, `restart_replay`,
   `seek_replay_t`, `select_incident`, `set_layer`, `close_corridor`, `draft_advisory`,
   `inject_scenario`, `publish_plan`, `generate_bandobast`, `draft_order`,
   `approve_briefing`, `triage_incident`, `vision_verify` implemented + tested.
2. 🟡 **Always-listening + wake word** — optional enhancement (§6.5). Hold-to-talk
   shipped + sufficient.
3. 🟡 **Client STT fallback (Web Speech)** — optional (§6.6); Sarvam is primary.
4. 🟡 **Barge-in** — optional polish.
5. 🟡 **Unify Field-page voice** — optional dedup.

> 1 is the only one that mattered for "whole-site live" — done. 2–5 are nice-to-have.

### 6.3 Voice pipeline (end-to-end)

```
[continuous mic] --VAD--> wake-word("Praharī")? --yes--> capture utterance
   │                                                         │
   │ (client) Web Speech API (en, instant)  ◄── fallback ──┐ │
   ▼                                                       │ ▼
POST /voice/turn { audio_b64, lang, ui_snapshot, voice_context }
   │  backend: Sarvam STT → intent (LLM/template) → commands[] + speak_text
   ▼
{ transcript, commands:[...], speak:"...", audio_b64 }
   │  frontend: executeVoiceCommands(commands)
   │     • read-only cmds  → apply immediately (navigate, layers, replay, select)
   │     • mutation cmds   → HITL confirm card → on "confirm" → api.* call
   ▼
TTS playback (audio_b64 or api.voiceTts) ; barge-in stops playback on new speech
   │  every STT/TTS/command → audit log {type, locale, text, sarvam_request_id, action}
```

### 6.4 Complete voice command catalog (whole-site coverage)

> Every page action must have a voice intent. **R** = read-only (apply immediately),
> **M** = mutation (HITL confirm required). Each maps to an existing store action or
> `api.*` method — no new business logic, just dispatch.

| Intent | Type | Example utterance (EN) | Executor target |
|---|---|---|---|
| `navigate` | R | "open the forecast page" | router.push (`config/nav.ts`) |
| `set_date` | R | "set date to March 7" | `ui-store.setDate` |
| `set_shift` | R | "evening shift" | `ui-store.setShift` (1/2/3) |
| `select_corridor` | R | "select Silk Board" | `ui-store.setSelectedCorridor` + `map_fly_to` |
| `select_incident` | R | "open incident 42" | `ui-store.setSelectedIncident` |
| `map_fly_to` | R | "zoom to Hebbal" | `map-store` center/zoom |
| `toggle_layer` / `set_layer` | R | "show severity layer" | `map-store.layers` |
| `set_frame_hour` | R | "go to 6 pm" | `replay-store` frameHour |
| `set_playing` / `set_speed` | R | "play at 16x" | `replay-store` |
| `restart_replay` / `seek_replay_t` | R | "restart replay" | `replay-store` |
| `set_drawer` | R | "open the right panel" | `ui-store.drawer` |
| `read_status` | R | "what's the coverage now" | speak from `kpi-store` + `/voice/context` |
| `ack_incident` | M | "acknowledge incident 42" | `api.incidents/{id}/ack` |
| `approve_action` / `action_override` | M | "approve action 3" | `api.actions/{id}/approve` |
| `close_corridor` | M | "close KR Puram" | `api.closeCorridor` |
| `inject_scenario` | M | "inject a surge at Marathahalli" | `api.injectEvent` |
| `draft_advisory` | M | "draft an advisory" | `api.advisory` |
| `draft_order` | M | "draft a deployment order" | `api.draftOrder` |
| `generate_bandobast` | M | "make a bandobast plan" | `api.bandobast` |
| `publish_plan` | M | "publish the plan" | `api.deployments` |
| `approve_briefing` | M | "approve the briefing" | briefing approve |
| `triage_incident` | M | "triage incident 42" | `api.triage` |
| `vision_verify` | M | "verify the photo" | `api.visionVerify` |

**Implementation note:** keep a single `COMMAND_REGISTRY` in
`lib/voice-executor.ts` mapping `type → {kind:'R'|'M', run(args, ctx)}`. The HITL
gate wraps every `kind:'M'` in a confirm card before running. This makes adding a
new voice command a one-line registry entry.

### 6.5 Wake word + continuous listen

- Add `hooks/use-wake-word.ts`: continuous `getUserMedia` stream → lightweight VAD
  (energy threshold or `@ricky0123/vad-web`) → on speech, run a tiny on-device
  keyword check ("Praharī") via Web Speech API (en) or a small wake-word lib.
- On wake → start utterance capture (`use-voice-input.ts`) → on silence (VAD) → send.
- A persistent setting `ui-store.voiceMode = 'off' | 'push' | 'wake'` controls it.
- Mic permission + a visible "listening" indicator on the orb (privacy: show when hot).

### 6.6 Client STT fallback (resilience)

- `lib/stt-web-speech.ts`: wrap `window.SpeechRecognition` (en-IN) for instant local
  transcription. Used only when `api.voiceStatus()` reports voice disabled/unreachable
  **and** language is English. Kannada/Hindi always route to Sarvam.
- The transcript still goes to `/voice/turn` (or a `/voice/intent` text route) for
  intent→commands so behavior is identical regardless of STT source.

### 6.7 Barge-in + TTS

- In `lib/voice-playback.ts`, expose `stopVoicePlayback()`; the wake/VAD loop calls it
  when speech is detected during playback (barge-in).
- TTS text stays **short, server-templated** (`voice/scripts.py`) per the HITL/honesty
  rule — read back the action + key numbers, never long monologues.

### 6.8 Voice settings + audit

- `settings/model` (or a new `settings/voice`): toggle `voiceMode`, language default,
  spoken-alert tier (`off|critical|actionable`), mic/speaker test. Persist in
  `ui-store` (`prahari-ui`).
- Every STT/TTS/command audited via the existing hash-chain audit
  (`core/audit.py`) → visible on `settings/audit`. Record
  `{type, user_id, locale, text, sarvam_request_id, action_taken}`.

### 6.9 Voice acceptance scenarios (must pass)

1. Hands-free: say "Praharī" → "show Silk Board risk this evening" → map flies +
   severity/risk shown + spoken summary. (R chain, no confirm.)
2. Mutation + HITL: "close KR Puram and draft the diversion" → confirm card → "yes" →
   `/close-corridor` + `/advisory` fire → spoken "done, alt route via …".
3. Bilingual: a Kannada utterance routes through Sarvam, executes same commands.
4. Resilience: backend voice down → English still works via Web Speech fallback.
5. Barge-in: speaking during TTS stops playback and starts a new turn.

---

## 7. Environment & configuration matrix

| Variable | Local (`.env.local`) | Prod (`.env.prod`) | Consumed at |
|---|---|---|---|
| `NEXT_PUBLIC_API_BASE` | `/api/py` | `/api/py` | `lib/env.ts:1` |
| `BACKEND_URL` | `http://127.0.0.1:8000` | `REPLACE_AWS_API_URL` | BFF `route.ts:57` |
| `NEXT_PUBLIC_SSE_BASE` | `/api/stream/alerts` | `REPLACE_AWS_API_URL/stream/alerts` | `lib/env.ts:2` |
| `NEXT_PUBLIC_ALLOW_FIXTURES` | `true` | `false` | BFF fallback `route.ts:393` |
| `NEXT_PUBLIC_ENABLE_MAPPLS` | `false` | `false` (finale: `true`) | `lib/mappls-sdk.ts:13` |
| `NEXT_PUBLIC_MAPPLS_*` | — | finale only | `lib/mappls-sdk.ts:5-10` |

Backend flags (`backend/settings.py`, all default **OFF**):

| Flag | Enables | Readiness prop |
|---|---|---|
| `PRAHARI_ENABLE_VOICE` | `/voice/*` | `voice_ready` (+ `SARVAM_API_KEY`) |
| `PRAHARI_ENABLE_LLM` | LLM chat/briefing/intent | `llm_ready` (+ provider key) |
| `PRAHARI_ENABLE_VALKEY` | Redis cache | — |
| `PRAHARI_ENABLE_DB` | Postgres audit | `db_ready` (+ `DATABASE_URL`) |
| `PRAHARI_ENABLE_MAPPLS` | Mappls services | `mappls_ready` (+ token) |

> For full live voice: set `PRAHARI_ENABLE_VOICE=true` + `SARVAM_API_KEY`, and
> `PRAHARI_ENABLE_LLM=true` + provider key (intent parsing is far better with the
> LLM; template fallback still works without it).

---

## 8. SSE / live engine integration

- Backend `GET /stream/alerts?date&shift&interval&kpi_every` replays real ASTraM
  events (`routers/stream.py:99`) as `incident.new` / `alert.tier` / `kpi.update`.
- Frontend SSE proxy `app/api/stream/alerts/route.ts` → `hooks/use-sse.ts:64`
  writes to `alert-store` / `kpi-store`.
- Replay clock `hooks/use-replay-clock.ts:42` (30 sim-sec/real-sec × speed 1/4/16)
  drives the event layers + frame selection; `VoiceContextProvider` bridges the clock
  to `replay-store` and recomputes voice KPIs each tick (`use-voice-context.ts:198`).
- **Integration point for voice:** `seek_replay_t` / `set_speed` / `set_playing`
  voice commands drive the same `replay-store` handlers (already registered at
  `use-voice-context.ts:161`).
- **New:** when `severity`/`clearance` layers are on, the SSE `incident.new` payload
  can be enriched with the event's `pred_label` (join `severity_events` by
  `corridor_id` server-side in `alerts_svc`).

---

## 9. Conflicts & cleanups (WS-D, do early)

1. Replace stale MEXCLP/90.4/7.9 strings (backend templates + frontend fixtures) with
   live MCLP / 92.09 / 6.63 from `allocation_summary.json`.
2. Make the `allocation_summary` loader read the **rich** key set.
3. Align `DivertRes` (`alt`, `src`, `dst`, `stretch_min`).
4. Expose `betweenness`, `dist_bottleneck_km` on `/corridors`.
5. Add the new artifacts to AppCtx (§4.1).
6. Apply `shift_to_internal` on every new shift-param endpoint.
7. Don't expect `conf` from the forecast parquet (derive in backend).
8. Surface honest post-event clearance MAE (105.65), not CV (52.3).
9. Delete dead route dirs (§5.5).

---

## 10. Testing & acceptance

### 10.1 Backend (pytest, `backend/tests/`)
- New endpoint tests: `/severity`, `/severity/events`, `/clearance`, `/post-event`,
  `/model-card/calibration`, `/corridors` (betweenness present), `/diversions`.
- Contract tests: shapes match `ml/src/contracts.py` + JSON files.
- Shift mapping: FE `1|2|3` → internal `0|1|2`.

### 10.2 Frontend
- Each new hook renders with live backend **and** with fixtures (toggle
  `ALLOW_FIXTURES`).
- Map layer toggles add/remove severity/clearance/betweenness without errors.
- Post-event page renders all 9 lessons.

### 10.3 End-to-end smoke (manual, after backend restart)
1. `GET /health` + `/ready` green; `/model-card` shows calibration `slope≈0.994`.
2. Map renders, replay streams 250 events for best_day, SSE alerts fire.
3. Severity/clearance/betweenness layers toggle and show real values.
4. Post-event page lists lessons (public_event clearance off by ~397 min, etc.).
5. Voice: run the five §6.9 scenarios.

### 10.4 Voice test matrix
| Scenario | Lang | Expect |
|---|---|---|
| Navigate + select | EN | page changes, corridor selected, spoken confirm |
| Mutation + HITL | EN | confirm card, action fires only on "yes" |
| Bilingual | KN | Sarvam STT, same commands execute |
| Fallback | EN | works with backend voice down (Web Speech) |
| Barge-in | EN | TTS stops on new speech |

---

## 11. Deployment wiring

- **Backend (AWS, t3.medium ≈ 4 GB):** `uvicorn backend.main:app`; mount
  `ml/artifacts/` (regenerated by `run_all.py`); set `PRAHARI_ENABLE_VOICE/LLM` +
  keys for the live demo; `cors_origins` → the Vercel URL. **Restart on every
  artifact regeneration** (artifacts load once at lifespan).
- **Frontend (Vercel):** fill `.env.prod` (`REPLACE_AWS_API_URL`,
  `REPLACE_VERCEL_APP_URL`); `ALLOW_FIXTURES=false` in prod.
- **Mappls (finale only):** flip `NEXT_PUBLIC_ENABLE_MAPPLS=true`, whitelist the
  exact Vercel domain (trailing slash must match) to avoid the blank-map bug.
- **Secrets:** `.env.prod` is gitignored + uncommitted (verified) — keep it so.

---

## 12. Phased rollout (suggested order)

| Phase | Work-stream | Deliverable | Depends on |
|---|---|---|---|
| **P0** | WS-D | Fix stale OR numbers, schema drift, delete dead routes | — |
| **P1** | WS-A | AppCtx + `/severity`, `/clearance`, `/post-event`, `/calibration`, `/corridors` augment | P0 |
| **P2** | WS-B | Map layers (severity/clearance/betweenness) + hooks | P1 |
| **P3** | WS-B | Post-event page + calibration panel + severity "why" drawer | P1 |
| **P4** | WS-C | ✅ DONE — 26 leaf cmds + confirm_required, switch-dispatch, HITL | P1 (mutation endpoints) |
| **P5** | WS-C | Wake word + continuous listen + VAD + barge-in | P4 |
| **P6** | WS-C | Client STT fallback + unify Field voice + voice settings/audit | P4 |
| **P7** | all | E2E + voice acceptance (§6.9, §10) + deploy | P2–P6 |

Each phase is independently shippable; backend restart required after P1.

---

## 13. Risk register

| Risk | Impact | Mitigation |
|---|---|---|
| Backend serves stale artifacts | UI shows old numbers | Restart uvicorn after `run_all.py`; add `loaded_at` to `/health` |
| Voice intent misfires on mutation | Wrong action dispatched | HITL confirm on every `kind:'M'`; audit log |
| Sarvam latency / outage | Voice feels slow / dead | Streaming TTS, Web Speech fallback (en), template intent fallback |
| Wake word false positives | Mic hot unexpectedly | VAD threshold + visible "listening" indicator + `voiceMode='push'` default |
| Mappls domain mismatch | Blank map at finale | Exact whitelist incl trailing slash; raster fallback always on |
| Schema drift (alloc_summary/diversions) | 422 / render errors | Contract tests (§10.1); read rich keys |
| Shift off-by-one | Wrong shift data | `shift_to_internal` on every endpoint + test |

---

## 14. Appendix — authoritative artifact schemas (quick reference)

```
forecast.parquet        corridor_id, date, shift_id, lambda_point, lambda_upper           (~9576 rows)
allocation.parquet      date, shift_id, p, corridor_id, units, covered, exp_resp_min
staffing.parquet        corridor_id, shift_id, a_offered, c_required, q                    (21×3)
severity_corridor       corridor_id, severity_index, n_events, share_elevated, share_critical (21)
severity_events         event_id, corridor_id, pred_class, pred_label,
                        proba_low, proba_elevated, proba_critical, top_drivers("|"-joined) (8173)
clearance_corridor      corridor_id, exp_clearance_min, n_events                           (21)
corridors.csv           corridor_id, name, lat, lon, zone, police_station,
                        betweenness, dist_bottleneck_km                                    (21)
frames.pkl              {(date,shift_id,p): {risk{cid:λ_upper}, placement{cid:units},
                          coverage_pct, exp_resp_min, diversions{}, briefing{orders[],summary}}}
diversions.json         {cid: {primary[], alt[], preempt[], barricade{IRC SP:55, zones[5],
                          devices{}}, src, dst, stretch_min{primary,alt}}}
allocation_summary.json coverage_pct, expected_coverage_pct, gini, exp_resp_min, q, p, vuln,
                        sim_table{}, vs_baselines{}, or_robustness{}, service_note{}
post_event_report.json  forecast{overall, per_corridor[21], under/over_forecast},
                        severity{overall, by_event_type[], by_event_cause[12]},
                        clearance{overall, per_corridor[21], by_cause[11], worst_corridors[5]},
                        lessons[9]{domain, severity, finding, action, rank}
metrics.json            walk_forward{poisson_dev:1.0907, mae, rmse, precision_at_k, pai, pei},
                        baselines{seasonal_naive, hist_mean, uniform},
                        calibration{method:isotonic, bin_table[10], bin_mae 0.181→0.020,
                          slope 1.377→0.994}, blend_w{selected:0.6, candidates},
                        or_robustness{headline_method:mclp, coverage 92.09, exp_resp 6.63,
                          severity_fusion, severity_shift, service_time},
                        severity{f1_macro:0.7174, f1_weighted:0.8321, per_class, leakage_self_check},
                        clearance{cv{mae_min:52.3, baseline 56.0}}, post_event{...}
tt_matrix.npy           21×21 minutes (row order = corridors.csv order)
```

**Key honest numbers to display (no overclaiming):**
- Forecast beats all baselines: poisson_dev **1.0907** vs hist 1.136 / seasonal 1.758
  / uniform 1.621; PICP **0.918**; calibration slope **0.994** (fixed from 1.377).
- OR headline **MCLP**: coverage **92.09%** / exp_resp **6.63 min** vs no-action
  48.07% / 10.81 min.
- Severity F1 macro **0.7174**, leak-safe. Clearance CV MAE **52.3 min** < 56.0
  baseline; honest post-event MAE **105.65 min** (heavy-tail, surfaced as a lesson).

---

---

## 15. Voice command wire contract (backend → frontend)

The backend `/voice/turn` (and the text intent route) returns this exact JSON. The
frontend `executeVoiceCommands` consumes `commands[]`; `speak` is read back via TTS.

```jsonc
{
  "transcript": "close KR Puram and draft the diversion",   // Sarvam STT (or Web Speech)
  "locale": "en-IN",                                          // en-IN | kn-IN | hi-IN
  "intent": "compound",                                       // single | compound | query
  "speak": "Closing KR Puram. Alternate via Old Madras Road. Confirm?",
  "audio_b64": "…",                                           // optional pre-rendered TTS
  "requires_confirm": true,                                   // true if any command is kind:'M'
  "commands": [
    { "type": "close_corridor", "kind": "M",
      "args": { "corridor_id": 7, "date": "2024-03-07", "shift": 2 } },
    { "type": "draft_advisory", "kind": "M",
      "args": { "closed_corridor": 7 } }
  ],
  "grounding": [                                              // per-number provenance (honesty)
    { "claim": "coverage 92.09%", "source": "allocation_summary.json" }
  ]
}
```

**Frontend handling rules:**
- `kind:'R'` commands run immediately in array order.
- `kind:'M'` commands are queued behind one HITL confirm card; on "confirm" they run
  in order, each through the existing `api.*` method; on "cancel" none run.
- After execution, the orb speaks a short result (templated) and writes an audit entry.
- Unknown `type` → speak "I can't do that yet" (never silent-fail).

> **Shipped impl note:** `lib/voice-executor.ts` dispatches via a `switch` over the
> 26 leaf `type`s (+ `confirm_required`), each calling the same Zustand store action /
> `api.*` the buttons use. Drift between FE command union and BE emitter is locked by
> `backend/tests/test_voice_contract_conformance.py`. The registry below is the
> equivalent conceptual shape (adding a command = one switch arm + conformance entry).

**`COMMAND_REGISTRY` (conceptual shape):**

```ts
type Cmd = { kind: 'R' | 'M'; run: (a: any, ctx: ExecCtx) => Promise<void> | void };

export const COMMAND_REGISTRY: Record<string, Cmd> = {
  navigate:        { kind: 'R', run: (a, c) => c.router.push(navHref(a.target)) },
  set_date:        { kind: 'R', run: (a, c) => c.ui.setDate(a.date) },
  set_shift:       { kind: 'R', run: (a, c) => c.ui.setShift(a.shift) },
  select_corridor: { kind: 'R', run: (a, c) => { c.ui.setSelectedCorridor(a.corridor_id); c.map.flyTo(a.corridor_id); } },
  toggle_layer:    { kind: 'R', run: (a, c) => c.map.toggleLayer(a.layer, a.on) },
  set_playing:     { kind: 'R', run: (a, c) => c.replay.setPlaying(a.playing) },
  seek_replay_t:   { kind: 'R', run: (a, c) => c.replay.seek(a.t) },
  // … all R commands …
  close_corridor:  { kind: 'M', run: (a)    => api.closeCorridor(a) },
  inject_scenario: { kind: 'M', run: (a)    => api.injectEvent(a) },
  draft_advisory:  { kind: 'M', run: (a)    => api.advisory(a) },
  draft_order:     { kind: 'M', run: (a)    => api.draftOrder(a) },
  generate_bandobast:{ kind:'M', run: (a)   => api.bandobast(a) },
  publish_plan:    { kind: 'M', run: (a)    => api.deployments(a) },
  triage_incident: { kind: 'M', run: (a)    => api.triage(a) },
  vision_verify:   { kind: 'M', run: (a)    => api.visionVerify(a) },
  ack_incident:    { kind: 'M', run: (a)    => api.ackIncident(a.id) },
  approve_action:  { kind: 'M', run: (a)    => api.approveAction(a.id) },
  // … 26 leaf total + confirm_required …
};
```

Adding a new voice capability = **one registry entry** + (if mutation) it is auto-gated.

---

## 16. File inventory — create / modify

**Backend — create:**
```
routers/severity.py        GET /severity, GET /severity/events
routers/post_event.py      GET /post-event
routers/diversions.py      GET /diversions (list)
routers/allocation.py      GET /allocation
schemas/severity.py        SeverityRow, SeverityEventsRes
schemas/post_event.py      PostEventRes
```
**Backend — modify:**
```
data/artifacts.py          + post_event, severity_events fields & loaders
routers/clearance.py       + GET /clearance (list over clearance_corridor)
routers/model.py           + GET /model-card/calibration ; + blend_w field
routers/corridors.py       expose betweenness, dist_bottleneck_km
schemas/common.py          Corridor + betweenness, dist_bottleneck_km
schemas/divert.py          DivertRes: alt, src, dst, stretch_min
main.py                    register new routers
voice/orchestrator.py      emit full command set (§6.4)
ai/prompts.py              intent prompt covers all 26 intents (✅ shipped)
routers/voice_context.py   + severity/clearance/post-event in snapshot
services/{briefing,draft_order}_svc.py, voice/scripts.py  read MCLP numbers from alloc_summary
```
**Frontend — create:**
```
app/(app)/post-event/page.tsx       after-action + lessons feed
hooks/use-severity.ts               api.severity / severityEvents
hooks/use-post-event.ts             api.postEvent
hooks/use-calibration.ts            api.calibration
hooks/use-wake-word.ts              continuous listen + VAD + wake word
lib/stt-web-speech.ts               client STT fallback (en)
components/map/layers/severity-layer.ts, clearance-layer.ts, criticality-layer.ts
components/post-event/lesson-card.tsx, reliability-diagram.tsx
```
**Frontend — modify:**
```
lib/api/client.ts                   + severity/postEvent/calibration/clearanceList/diversionsList/allocation
lib/voice-executor.ts               ✅ 26 leaf + confirm_required, switch-dispatch + HITL gate
components/voice/voice-orb.tsx       wake/continuous mode, barge-in, listening indicator
components/map/map-canvas.tsx        register 3 new layers (gated by map-store)
stores/map-store.ts                 + severity/clearance/betweenness layer toggles
stores/ui-store.ts                  + voiceMode, voiceLangDefault, spokenAlertTier
app/api/py/[...path]/route.ts        fixtures for new endpoints
config/nav.ts                        + Post-event nav item
settings/transparency/page.tsx       calibration reliability diagram
settings/model/page.tsx              blend_w note
incidents/page.tsx, corridors/[id]   severity "why" drivers from severity_events
fixtures.ts + grep MEXCLP/90.4/7.9   replace with MCLP/92.09/6.63
delete: app/dashboard, app/login, app/resources, stray app/forecast, app/map-test
```

---

## 17. Definition of Done (sign-off checklist)

**Data completeness (nothing left) — ✅ DONE:**
- [x] All 16 artifacts reachable via an endpoint (§3 no 🔴 in "Endpoint").
- [x] Every endpoint surfaced in the UI (map layers + pages + panels).
- [x] `/corridors` returns `betweenness` + `dist_bottleneck_km` (verified).
- [x] Post-event lessons on `/post-event` (PS2 "post-event learning" satisfied).
- [x] Calibration reliability diagram on Transparency (slope 1.377→0.994).
- [x] frontend `tsc` 0 errors; backend 70 routes; new endpoints 200 + real data.

**Voice (whole-site live control) — ✅ SHIPPED:**
- [x] All **26 leaf commands + `confirm_required`** implemented (0 "unknown command").
- [x] Every mutation goes through HITL confirm + audit; HITL synced voice ↔ tap.
- [x] Bilingual (KN/EN/HI) via Sarvam.
- [x] Contract drift guarded (`test_voice_contract_conformance.py`).
- [x] **143 voice tests pass** (was 51); frontend `tsc` 0 errors; backend voice suite green.
- [x] All 10 critical bugs (C1–C10) fixed (incl. AM/PM scrub, "open first incident" selects).
- [x] Docs: `docs/VOICE.md`.
- [ ] *(optional)* Wake word + continuous listen + barge-in; `voiceMode` persists.
- [ ] *(optional)* Web Speech EN fallback.

**Correctness/cleanup:**
- [ ] No stale MEXCLP/90.4/7.9 strings anywhere (backend + frontend).
- [ ] `alloc_summary` / `diversions` rich-key parsing; `shift_to_internal` everywhere.
- [ ] Dead route dirs deleted.
- [ ] Backend restarted after artifact regen; `/health` shows fresh `loaded_at`.

**Deploy:**
- [ ] Backend on AWS serving regenerated artifacts; CORS → Vercel URL.
- [ ] Vercel `.env.prod` filled; `ALLOW_FIXTURES=false`; E2E smoke green.

---

*End of plan. Build order: §12. Nothing in §3 is left unmapped. Voice catalog: §6.4 + §15.*
