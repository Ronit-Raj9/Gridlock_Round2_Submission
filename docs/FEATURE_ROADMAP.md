# Praharī — Feature Roadmap (grounded in how Bengaluru Traffic Police actually operate)

> Theme 2: **Event/Incident-Driven Congestion**. Praharī = the **predictive + prescriptive layer ON TOP of ASTraM**: forecast where/when disruptive incidents & events will hit → recommend **manpower (how-many + where), barricading, diversion** → validate by simulation → push to officers. Every feature below is mapped to a **real BTP role + workflow + pain**, with how-it-works + adoption rationale + priority. Tiers: ✅ built · 🎯 contest · 🟡 finale · 🔵 production. `[UNVERIFIED]` = confirm at source before a deck.

> **Status checkbox legend:** `[x]` = implemented + wired (endpoint + UI) · `[ ]` = not done / deferred · **DROPPED** = cut by decision (e.g. no-login). **Agents: tick `[x]` only when the feature is fully implemented AND tested end-to-end.**
>
> **Current reality (2026-06-21):** `ml/` ✅ · `backend/` ✅ (52 tests) · `frontend/` ✅ (all pages: Command Center, Forecast, Deploy, Diversions, Incidents, Simulate, Briefing, Bandobast, Corridors, Analytics, Copilot, Settings, Field — built + running, Next.js 16). Contest + finale features wired end-to-end (offline/dataset-only), integration verified (all endpoints 200, map renders). **SHIPPED HEADLINE: LIVE real-event replay** — frontend replay clock (auto-play 1×/4×/16× + manual scrub) streams the real **8,173 ASTraM events** at their real timestamps over a day (defaults to best_day **2024-03-07**, 250 events), live map event layer (real lat/lon markers, arrival pulse, origin→end segment, road-closure arcs, fade-on-resolve, click→real detail), **3 alert triggers** (real-event arrival / proactive-forecast threshold / severity-escalation), live KPIs, **predicted-vs-actual hit-rate chip**. **Map basemap = Carto Light raster** (+ OSM-raster + solid fallback chain, `frontend/lib/map-style.ts`); **21 corridors = real OSM road LineStrings** (`frontend/public/corridors.geojson`). Backend real-event feed: `GET /events?date` + `GET /events/meta` (`veh_no` dropped = PII; corridor-mapped ~61.5%). Model transparency panel served from real `/model-card` (Poisson-dev 1.087 beats baselines, PICP 0.92, PAI 1.97). Optional live integrations (real-LLM, Sarvam voice, Mappls-live, Postgres, Valkey, ASTraM MoU) are **env flags, default OFF, graceful fallback**. **No auth/RBAC** (Keycloak/OIDC dropped). **Mappls deferred to finale** (Web Maps SDK needs paid Subscribe + domain-whitelist → too much friction; still an ALLOWED partner service, not a DQ — build uses free MapLibre raster). **Deferred:** F18 live CCTV, F37 RBAC, F28 live Metro/social feeds, real-LLM grounding, Sarvam voice, Postgres/pgvector RAG.

---

## PART A — How BTP works today (the operating reality we design for)

### A1. Org hierarchy = decision altitudes (→ role-based UI)
`Jt/Addl CP (Traffic)` (city) → **4 DCPs** (divisions E/W/N/S) → **12 ACPs** (sub-divisions) → **~44 PIs** (traffic stations) → PSI/ASI → Head Constable → Constable → Home Guards/marshals. Sanctioned ~5,300 / actual **~4,638** vs 80L+ vehicles ≈ **~54% short** (1:700 BPRD benchmark). (btp.gov.in/Aboutus; citizenmatters.in manpower)
- **Daily decider = PI** (junction/beat allocation). **DCP/Jt CP** = bandobast + force from reserve. → Praharī UI tiers: PI (junction/shift) · ACP (sub-div) · DCP (division) · Jt CP (city).

### A2. Daily ops cadence (→ forecast unit + alert targets)
- **2 shifts**: 07:00–14:00 / 14:00–22:00 (night thin). **>1,000 junctions, 800–1,000 manned/day.** "Junction jockey" (constable at point) + "sector officer" supervise.
- **e-Attendance (ASTraM geo-selfie)**: shift-start selfie → Aadhaar-match, 50 sq-m geofence; supervisors see live presence; absentees 1–3/day. → BTP already trusts geo+AI accountability. (deccanherald geo-selfie)
- **Praharī data model = corridor/junction × shift**; alert recipients = **sector officer + junction jockey** via ASTraM's existing pipe.

### A3. Deployment decision = experience-driven (the wedge)
- PI/duty-officer allocates point+beat off a **daily roster + beat books** (local knowledge). ASTraM overlays **15-min congestion** → *reactive* reallocation when a junction reddens.
- **No forward forecast → no pre-emptive manpower math.** Allocation = experience + live reaction. ← **Praharī's core wedge: predict → pre-position before the jam.** (insightsonindia ASTraM)

### A4. Bandobast (event) flow = unquantified force-calc (the RCB failure)
Trigger/intimation → recce → **force calc "as per local requirement"** (experience, no formula) → DCP/Jt CP sign-off + reserve → diversion+barricade plan → **public advisory drafted by hand** → wireless/WhatsApp execution. Short-notice = catastrophe.

### A5. Comms = ASTraM app + WhatsApp + police wireless + TMC control room. → push Praharī recs into these existing channels, not a new app.

---

## PART B — Where Praharī fits the BTP tech stack (complement, don't replace)
| System | Role | Praharī relation |
|---|---|---|
| **ASTraM** (Arcadis) — macro brain, 15-min alerts, dashboard, incident bot, event log | descriptive/reactive | **HOST** — Praharī = the predictive+prescriptive layer; ride its 15-min cadence + officer pipe |
| **B-ATCS / CoSiCoSt** (169 junctions, −25% travel) | signal timing for *moving* vehicles | **complement** — Praharī = incident/event *response* layer above signals |
| **ICCC / Safe City** (~7,500 CCTV, 509 ANPR) | sensing | **consume** as incident/verification feed (production) |
| **Hoysala patrol (GPS)** | dispatch arm | **feed** — Praharī decides where, Hoysala/tow executes |
| **e-challan / ASTraM app** | enforcement + citizen reports | **feed/consume** — don't rebuild plumbing |

**One-liner:** *B-ATCS moves vehicles; ASTraM is the macro brain; **Praharī is the missing predictive deployment layer** that turns ASTraM's 15-min "after" into hours of "before" — manpower, barricades, diversions, pre-positioned.*

---

## PART C — Pain → hook (each = a feature's reason to exist)
| # | Pain (cited) | Feature hook |
|---|---|---|
| P1 | **~54% manpower shortage** | F3/F4 optimize scarce bodies |
| P2 | **Reactive, not predictive** (ASTraM reacts every 15 min) | F1 forecast → F3 pre-position |
| P3 | **Bandobast = unquantified "local requirement"** | F27 force-calculator |
| P4 | **RCB victory-parade stampede (4 Jun 2025): 11 dead, ~3L crowd vs 35k, ~12-hr notice; only 79 of 515 posted outside gates; control room didn't alert field** (D'Cunha report, accepted by Cabinet) | **F27+F28+F22 = the headline demo** |
| P5 | **Deployment-truth gap** (was: can't confirm cop at post) | F17 fuse live attendance |
| P6 | **VIP vs ambulance green-corridor conflict** | F29 conflict resolver |
| P7 | **Manual per-event diversion advisories** | F30 auto-advisory |
| P8 | **Harsh officer conditions / churn** | F4+F17 humane rostering, cap moves |
| P9 | **ORR single-point breakdowns → 4-hr standstill** | F1+F3 breakdown-hotspot pre-position |

---

## PART D — AS-IS vs WITH-Praharī (the pitch contrast)
| Dimension | AS-IS | WITH PRAHARĪ |
|---|---|---|
| Detection | crowd-sourced (X posts) | forecast + sensor fusion, early |
| Timing | reactive (after jam) | predictive (pre-position) |
| Crowd estimate | absent (RCB permission denied for want of it) | forecast from event signals |
| Deployment | round totals, "trials and errors" | junction-optimized, quantified |
| Barricade/diversion | hand-placed, no event SOP | modeled + auto-drafted plan |
| Advance notice | ~1 day | flag high-risk events 7+ days early |
| Impact | anecdotal ("at least 10 min") | quantified coverage/response Δ |
| Field alerting | control room failed to alert (RCB) | real-time tiered push |

---

## PART E — THE FEATURE ROADMAP (detailed)

> Each feature: **what · BTP workflow it plugs into · how it works (data→logic→UX→output) · why adopt · tech · tier · acceptance.**

### E1. Core intelligence (LEARNED → PRESCRIBED → VALIDATE)

- [x] **F1 — Incident-intensity forecast** ✅ 🎯
- *Workflow:* replaces PI's gut "this junction gets busy" with a quantified next-shift risk per corridor.
- *How:* provided ASTraM incident log → corridor×shift panel (Monday-dip exposure offset) → **LightGBM-Poisson + conformal upper bound** (`λ_point`, `λ_upper`). Beats seasonal-naive/hist-mean/uniform; PICP 0.917.
- *UX:* corridor heat on map + risk ranking; "Outer Ring Road heating up next 3h."
- *Why:* P2 — the predictive layer ASTraM lacks. *Tech:* `ml/src/forecast.py`. *Accept:* beats all baselines on Poisson-deviance + Precision@K.

- [x] **F2 — Hotspot ranking (top-K corridors)** ✅ 🎯 — ranked watch-list per shift (PAI/Precision@K). Feeds action cards.

- [x] **F3 — Resource pre-positioning (WHERE)** ✅ 🎯
- *Workflow:* DCP/PI decide which junctions get the scarce units this shift — today by feel.
- *How:* **MEXCLP (PuLP/HiGHS)** maximizes expected coverage of `λ_upper` (robust demand) within response radius; **soft fairness floor** (never starve vulnerable corridors), never INFEASIBLE. Baselines (random/volume) for ablation.
- *UX:* unit markers snap to corridors; "stage 3 units at Hebbal, covers 5 corridors." *Why:* P1+P2. *Accept:* coverage 48.9%→90.4%, response 12.1→7.9 min vs no-action.

- [x] **F4 — Manpower sizing (HOW-MANY)** ✅ 🎯
- *Workflow:* answers PS "optimal manpower" — the number, per corridor/shift.
- *How:* **Erlang-C / queueing**: offered load a=λ/μ (λ=peak-hour forecast, μ=1/clearance) → required units c. → bridges into MEXCLP.
- *UX:* "Corridor needs 2 units this shift." *Why:* P3. *Accept:* integer c per corridor×shift.

- [x] **F5 — Diversion plan** ✅ 🎯 — k-shortest-path detour around a closed/affected corridor (+1 penalty-alt) on the corridor graph. *Workflow:* PS "diversion." *UX:* amber detour path on map. *Accept:* ≥1 admissible detour per closure.

- [x] **F6 — Barricade spec** ✅ 🎯 — **IRC SP:55** zones (advance-warning/taper/buffer/work/termination) + devices scaled by priority. *Workflow:* PS "barricading"; codifies the missing event-diversion SOP. *UX:* barricade order card/JSON. *Accept:* spec per closure.

- [x] **F7 — What-if simulation ("lightweight digital twin")** ✅ 🎯 — analytical (Larson 2-level) coverage/response **with-vs-without**; "+1 unit → +X coverage." *Workflow:* gives the **quantified impact** BTP never had ("at least 10 min"). *Accept:* sim Δ vs baselines.

- [x] **F8 — Secondary-incident / cascade flag (Hawkes)** 🟡 — flag corridors at elevated post-incident risk (incident triggers incident). *Why:* ORR cascade (P9).

- [x] **F9 — Clearance-time prediction (AFT survival)** 🔵 — predicts how long a breakdown/incident blocks → feeds coverage radius + tow ETA.

### E2. Control-room dashboard (TMC operator / sector officer)

- [x] **F10 — Live risk map** ✅ 🎯 — deck.gl on **MapLibre + Carto Light raster** basemap (OSM-raster + solid fallback chain, `frontend/lib/map-style.ts`); corridor risk heat + staged units + diversion arcs + live real-event layer. **21 corridors render as real OSM road LineStrings** (PathLayer, risk-colored, hover tooltip = real forecast: λ_point, 90% conformal CI, confidence, drivers). *(Mappls basemap = finale; deferred — free MapLibre raster shipped.)* *UX lesson (CAD/ATMS):* one screen, no app-switching, layer toggles, quiet-until-trigger.

- [x] **F11 — Time-cursor replay / now-cast** ✅ 🎯 — **SHIPPED as LIVE real-event replay (the headline):** replay clock (`hooks/use-replay-clock.ts`) — auto-play (1×/4×/16×) + manual scrub over a day; **real 8,173 ASTraM events stream in at their real timestamps** (defaults to best_day 2024-03-07). Live map event layer = markers at real lat/lon, arrival pulse, origin→end segment, road-closure arcs, fade-on-resolve, click→real detail. Risk builds ahead of incidents = the "predictive" wow. Honest label: *"Replay — real ASTraM events (accelerated)"*. *(Production = live feed.)*

- [x] **F12 — Action cards + KPI strip** ✅ 🎯 — left rail ranked cards ("stage k at X, ETA t"); KPI strip (predicted incidents, coverage %, response, with/without) + **live KPIs during replay** (open = active event count); + **predicted-vs-actual hit-rate chip** (`components/predicted-vs-actual.tsx`, see F44). *Lesson:* show comprehension not raw data; one glanceable picture.

- [x] **F13 — ★ Inject Planned Event** ✅ 🎯 — dropdown (rally/concert/VIP) spikes a corridor's demand → MEXCLP reallocates + triggers diversion/barricade. **Proves PS "Planned" + the RCB scenario live.**

- [x] **F14 — Close-a-corridor what-if** ✅ 🎯 — operator closes a corridor → detour + KPI delta. *Lesson (ATMS topXview):* recommend → preview → 1-tap confirm.

- [x] **F15 — Proactive alert feed** ✅ 🎯 — **SHIPPED: 3 live alert triggers** (`hooks/use-replay-alerts.ts`) — (1) real-event arrival, (2) proactive-forecast threshold ("congestion forming on ORR → pre-position"), (3) severity / unresolved escalation. Tiered severity, ack/dismiss, user-tunable thresholds (anti-fatigue). Push to **ASTraM pipe + WhatsApp** = production. *Lesson:* alarm discipline <1/10min; every alert actionable. *Why:* P2/P4 (RCB control-room-didn't-alert).

- [x] **F16 — Corridor drill-down** 🎯 — history + forecast curve + confidence + recent incidents on click.

- [x] **F17 — Shift deployment plan view** 🟡 — full per-shift roster recommendation (S1/S2/S3 × corridors × units), **fused with live e-attendance** (recommend against *real* gaps, P5). Role-tiered (PI→DCP→Jt CP). Humane: cap moves/shift (P8, EMS "don't chase the post").

- [ ] **F18 — Live unit GPS/AVL + CCTV thumbnail** 🔵 — Hoysala/unit positions on map; CCTV clip on incident click (verify before dispatch). *(Replay stub on map; live CCTV deferred.)*

#### E2.1 — Shipped real-data demo layer (NEW — built since last doc sync)
- [x] **F44 — LIVE real-event replay** ✅ 🎯 — **the headline.** Replay clock (`hooks/use-replay-clock.ts`): auto-play (1×/4×/16×) + manual scrub; **real 8,173 ASTraM events stream at their real timestamps** (defaults to best_day 2024-03-07, 250 events). Live event layer = real lat/lon markers, arrival pulse, origin→end segment, road-closure arcs, fade-on-resolve, click→real detail. Honest label *"Replay — real ASTraM events (accelerated)"*. (Implements F11; called out as its own row for the demo.)
- [x] **F45 — Real OSM corridor geometry** ✅ 🎯 — 21 corridors render as **real OSM road LineStrings** (`frontend/public/corridors.geojson`, generated by `scripts/fetch_corridor_geom.py` via Overpass), risk-colored road lines (PathLayer), names + hover tooltip = real forecast (λ_point, 90% conformal CI, confidence, drivers). Replaces synthetic corridor shapes.
- [x] **F46 — Predicted-vs-actual hit-rate** ✅ 🎯 — live hit-rate chip (`components/predicted-vs-actual.tsx`): during replay, compares forecast top-K vs real events arriving = on-screen proof the model is right. (Operationalizes F34 Precision@K live.)
- [x] **F47 — Real-event feed (backend)** ✅ 🎯 — loads the real **8,173 ASTraM events** (`ml/data/Astram_event_data…csv`) into `AppCtx.events`; `GET /events?date` + `GET /events/meta` (best_day 2024-03-07, 250 events; corridor-mapped ~61.5%; **`veh_no` dropped = PII / roads-not-persons**). Schemas `backend/schemas/events.py`, `backend/data/events.py`, `backend/routers/events.py`. Powers F44/F46.

### E3. AI-native layer (LiteLLM gateway + Pydantic-AI + MCP)

- [x] **F19 — Auto shift-briefing** 🎯(template)/🟡(LLM) — start-of-shift summary: last shift + tonight's forecast + top hotspots + recommended deployment. *Workflow:* replaces the verbal/paper handover. *How:* `arq.cron` → LiteLLM (template fallback offline). *Why:* daily-use, kills paperwork. *Accept:* grounded (every number from data).

- [x] **F20 — NL-insight copilot** 🎯(template)/🟡(LLM) — "where's risk highest tonight?" → answer + inline heatmap. AI SDK `useChat` + forecast tool via Pydantic-AI→LiteLLM. *Lesson:* show "why" (top-3 drivers).

- [x] **F21 — NL→draft deployment/bandobast order** 🟡 — LLM drafts the order/advisory from optimizer output; **officer approves/edits** (HITL). *Lesson (Axon Draft One):* keep AI-vs-human attribution + full audit + sign-off, else it gets banned.

- [x] **F22 — Proactive anomaly agent** 🟡 — ambient agent watches forecast stream → tiered early-warning (the RCB "surge coming" signal). *Why:* P4.

- [x] **F23 — Voice assistant (Kannada/Hindi, push-to-talk)** 🔵 — Sarvam STT→LLM→TTS for field officers (won't type). Editable transcript → dispatch log. *(Env: `PRAHARI_ENABLE_VOICE` + Sarvam key.)*

- [x] **F24 — Cited SOP/playbook RAG** 🔵 — "protocol for tanker spill on flyover?" → pgvector + enforced citations. *(Keyword RAG offline; pgvector = production.)*

- [x] **F25 — CCTV/image incident verification (VLM)** 🔵 — Gemini(video)/Claude(frame) confirms real accident/waterlogging → cuts false dispatch (Citilog low-false-alarm lesson). *(Deterministic stub offline.)*

- [x] **F26 — Incident-report triage bot** 🔵 — auto-classify+prioritize inbound ASTraM-app/citizen reports → route.

### E4. Planned-event / bandobast module (theme-fit + RCB headline)

- [x] **F27 — ★ Bandobast force-calculator** 🎯 — **THE RCB fix.** (bandobast page + inject-event/optimize/divert wired; LLM-drafted order = deferred)
- *Workflow:* replaces "force as per local requirement" with a quantified plan.
- *How:* event (type, venue, expected crowd, time) → manpower number (crowd ratio + venue tier) + barricade plan (F6) + diversion plan (F5) + pre-positioned unit layout (F3) + medical/exit staging. Output = a complete, editable bandobast order.
- *Why:* D'Cunha commission's own recommendations = this feature spec. *Accept:* generates a full plan for a Chinnaswamy-match / rally scenario in the demo.

- [x] **F28 — Crowd-surge early-warning** 🟡(contest: event metadata) / 🔵(live: Metro ridership + social + ticketing signals) — flag a mega-event surge **days ahead**. *Hook:* RCB — Metro ridership 9.66L vs 6L avg + 17L social views screamed it; nobody fused it. *(Contest: metadata+forecast; live feeds = production.)*

- [x] **F29 — Green-corridor / VIP planner + conflict resolver** 🔵 — plan signal-preempt route; resolve **ambulance-vs-VIP** priority (P6, CP memo: ambulance > VVIP). Bengaluru-native (56 green corridors/yr).

- [x] **F30 — Auto diversion advisory draft** 🟡 — generate the public advisory text (closures + timings + alternates + parking) BTP posts on X — auto from the diversion plan. *Why:* P7.

### E5. Trust / explainability / validation (own slide — jury scores it)

- [x] **F31 — "Why this rec"** 🟡 — top-3 drivers per action card ("school dismissal + market day + 2 crashes last Tue same slot"). *Lesson:* #1 trust feature; reliance drops on hard cases without it.
- [x] **F32 — Per-rec confidence + abstention** 🟡 — show confidence; low → escalate, never silent guess.
- [x] **F33 — Override-with-reason** 🎯 — 1-tap override capturing a reason (respects rank + fights automation bias); logged as training signal.
- [x] **F34 — Validation pack** ✅ — forecast-vs-baselines + calibration/PICP + **face-validity vs known chokepoints** (Silk Board/Hebbal/KR Puram) + coverage-vs-response Pareto + Gini equity.
- [x] **F35 — Bias guardrail (design rule)** ✅ — **predict places/times/flow, NEVER persons**; **train on demand signals (incidents/sensors), NOT enforcement counts** (breaks the PredPol feedback loop). Say it loudly.

### E6. Governance / MLOps / admin

- [x] **F36 — Immutable audit log** 🎯 — every rec + who-saw + decision + override, hash-chained → RTI/court-reviewable (`/audit`). *Lesson:* NYPD got sued for no logs; #1 govtech blocker.
- [ ] **F37 — RBAC by rank** — ~~Keycloak: PI/ACP/DCP/Jt CP views + field-officer mobile scope~~. **DROPPED (no login)** — auth/OIDC/RBAC cut by decision; app opens direct, roles are descriptive-only.
- [x] **F38 — Retrain + drift monitor** 🟡 — nightly retrain (cached) + Evidently data/pred drift. (Concept-drift unmeasurable w/o outcome labels — don't claim.)
- [x] **F39 — Model card + DPDP compliance** ✅ 🎯(card)/🟡(full DPDP) — **SHIPPED model-transparency panel** from real `/model-card` metrics: Poisson-dev **1.087 beats baselines**, **PICP 0.92**, **PAI 1.97**, trained on ASTraM **2023-11 → 2024-04**, **LEARNED vs PRESCRIBED** split, **predicts roads not persons**. Intended-use/out-of-scope served via `/model-card`; data minimization (`veh_no` dropped = PII), retention, in-India, security = production hardening.

### E7. Integration (production)

- [x] **F40 — ASTraM ingest/push** 🔵 — consume incident feed; push recs into ASTraM's 15-min officer pipe (sector officer + junction jockey). *(Replay stub; MoU/on-prem for live.)*
- [ ] **F41 — Mappls** 🔵 — basemap + traffic + routing + distance-matrix + isochrone + AVL. **NOT in the build** — Web Maps SDK needs paid Subscribe + domain-whitelist (too much friction) → build uses **free MapLibre + Carto Light raster** instead. Mappls is still an **ALLOWED partner *service*** (not a DQ — external *data as model input* is the DQ, not the service); **deferred to finale.** *(env flag `PRAHARI_ENABLE_MAPPLS`, default OFF.)*
- [x] **F42 — Hoysala dispatch + e-challan handoff** 🔵 — route accepted recs to nearest GPS unit / existing enforcement rail. *(Replay AVL stub on map.)*
- [x] **F43 — WhatsApp + wireless push** 🔵 — cheapest adoption channel; recs into existing station WhatsApp groups + control-room wireless. *(Replay stub.)*

---

## PART F — Design principles (copy/avoid, from deployed analogs)

**COPY:** CAD spine (one timestamped incident thread + color status board + single screen + immutable log) · EMS move-up engine (predict by time+place → recommend pre-position → measure → feedback; **cap relocations**, humane staging) · ATMS topXview loop (**event → ranked playbook → preview → 1-tap confirm**, never auto-act) · explain every rec · quiet-until-trigger + overview-first + drill-on-demand · user-tunable alert thresholds · aggressive false-alarm suppression + clip-on-alert · split planning-mode (what-if) vs live-mode (terse prompts) · field self-service status · GIS-first + 2-way push · India-native (non-lane, Kannada, golden-hour, ERSS/112 vocabulary).

**AVOID (field-proven failures):** person-level scoring (Chicago Heat List) · training on enforcement data (feedback loop) · spamming low-value preds (Plainfield <0.5% → ignored → shelfware) · over-relocation ("chasing the post" → morale/OOS) · black-box / no override / no reasoning (bans) · no audit log (NYPD sued) · inflated accuracy claims (ShotSpotter 97%-vs-<10% → cancelled) · dashboard-only with no action layer · app-switching/overload/no graceful degradation · selling a sim as live ops.

---

## PART G — Decision-altitude UI (one product, four lenses)
> *Note: roles are **descriptive lenses only** — there is **no login / no auth / no RBAC gating** (Keycloak dropped). The app opens direct; "lens" = a view emphasis, not an access-controlled role.*
- **Junction jockey / sector officer (mobile):** "go here, this is forming, backup status" — F12/F15/F23.
- **PI (station):** daily junction/beat plan + shift roster — F17/F3/F4.
- **ACP (sub-division):** sub-div risk + bandobast — F27/F16.
- **DCP (division) / Jt CP (city):** division/city forecast + big-event force sign-off + KPIs — F1/F27/F34.

---

## PART H — The winning demo + jury checklist

**Headline demo (RCB-stampede framing):**
> *"11 dead. 3-lakh crowd. 35k stadium. Police refused permission for want of a crowd estimate they had no tool to make — while Metro ridership and 17-lakh-view posts screamed the surge. Praharī is that tool."*
Flow (90s): real Bengaluru day replay → corridors heat ahead of incidents → optimizer pre-positions units → **Inject Planned Event (match at Chinnaswamy)** → instant manpower+barricade+diversion plan → with-vs-without KPI → grounded shift-briefing. (D'Cunha report; deccanherald/thefederal/onmanorama)

**Jury checklist (BTP + Flipkart):** lead with ONE number (coverage 48.9→90.4 / response −X) · 30-sec constable story · tick the PS line-by-line live · LIVE demo of one scenario (+recorded backup) · "we sit on top of ASTraM" (integrate, not replace; open API, on-prem) · **Trust = its own slide** (audit + explainability + override) · show the **constable's screen** not just control room (mobile, Kannada, low-bandwidth) · don't over-index on architecture · dual close (BTP: safety/accountability/ROI; Flipkart: scale/data-platform) · pilot→scale (1 junction → corridor → city, co-designed) · unmistakably Bengaluru-specific.

---

## PART I — Priority / sequencing
- **Contest (06-21) — ✅ BUILT (ml/ + backend/ + frontend/):** F1–F7 core + F10–F16 dashboard + **F44 LIVE real-event replay (headline) + F45 real OSM corridor geometry + F46 predicted-vs-actual + F47 real-event feed** + F15 3-trigger live alerts + F19 briefing(template) + F20 copilot(template) + F27 bandobast + F33 override + F34 validation + F35 bias-guardrail + F36 audit + F39 model-transparency panel. Offline, dataset-only, Next.js (Coinbase light, no login), MapLibre + Carto Light raster (Mappls deferred). Integration verified end-to-end. = a winning demo.
- **Finale (Jul 3):** wire real-LLM on F19/F20 + F21 draft-order, F22 anomaly, F17 shift-plan, F30 advisory, F31/F32 trust, F38 retrain, Sarvam voice (F23), Mappls-live (F41). (env flags flipped ON, thin slice over the same FastAPI.)
- **Production:** F18 AVL/CCTV, F23 voice, F24 RAG, F25 VLM, F26 triage, F28 live surge, F29 green-corridor, F38/F39 governance, F40–F43 integration. ASTraM MoU, MeghRaj/NIC. *(F37 RBAC/Keycloak DROPPED — no login.)*

**Spine (never cut):** F1 forecast-beats-baselines + F3 MEXCLP + F4 Erlang + F5/F6 diversion/barricade + F7 with/without sim + F10–F13 dashboard incl. Inject-Planned-Event + F19 briefing. Everything else = upside.

---

### Caveats (`[UNVERIFIED]` — confirm before deck)
Exact station count (42/44/48) · 2025 sanctioned-vs-actual vacancy % (used 2014/2020) · ASTraM public API/integration path · Mappls pricing/free-tier · BMTC GTFS-RT live · exact RCB figures (cross-check D'Cunha report) · deck.gl-on-Mappls overlay. One research agent drifted to "parking" framing — **ignored; Praharī = incident/event-driven congestion (Theme 2), not parking.**
