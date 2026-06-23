# Praharī — Voice Control Implementation Plan (Exhaustive)

> **Goal.** User performs *every* dashboard action by voice — read, navigate, control UI, query ML, mutate (ack/approve) — with **complete context**, **zero context loss**, and **efficient** token usage. Voice is **additive**: nothing in the visual app is removed. Sarvam = ears + mouth (STT/TTS I/O only). `backend/ai/agent.py` = brain (grounded truth). `frontend/lib/voice-executor.ts` = hands (drives the same Zustand stores + `api.*` as buttons).

**Stack already in place (verified):**
- `backend/voice/stt.py` — Sarvam Saaras v3 (`transcribe`), httpx, threadpool-wrapped.
- `backend/voice/tts.py` — Sarvam Bulbul v3 (`synthesize`), per-lang speaker map.
- `backend/routers/voice.py` — `/voice/{status,stt,transcribe,tts,synthesize}`; gated on `settings.enable_voice` + `sarvam_api_key`; audits `voice.stt` / `voice.tts`.
- `backend/voice/scripts.py` — `assignment_script`, `alert_script` (templated, locale-aware).
- `backend/ai/agent.py` — `detect_intent`, `_forecast/_optimize/_divert/_briefing_answer`, `answer()`; grounded, sources returned.
- `backend/settings.py` — flags: `enable_voice`, `sarvam_*`, `voice_ready` property.
- Frontend: `useVoiceInput`, `voice-playback.ts` (TTS B64 play), Field page already does STT→TTS.

**Key principle:** Voice does NOT bypass the UI. It emits **structured `commands[]`** executed through the SAME code paths clicks use → parity + audit unchanged.

> **⚠️ Live-replay integration (read first).** The demo runs a **frontend replay clock** `t` over a once-loaded day of real ASTraM events (`GET /events?date`). Events reveal at `ts_start`, clear at `resolved_at`; KPIs recompute **client-side** as events accumulate to `t`. Voice MUST reflect *what's on screen at `t`*, not a per-shift batch — else number drift (the §7 anti-pattern). Two rules:
> 1. **Layer A carries the clock** — `UiSnapshot` includes `replay_clock_t`, `playing`, `speed`, live KPIs, and `active_incident_ids[]`.
> 2. **"What's happening now" = Layer A live KPIs**, NOT batch Layer B. Layer B (`/voice/context`) stays for forward-looking forecast/top-actions; make it clock-aware (`&t=`) only if voice needs server-side event filtering.
>
> **Build order: replay engine first, then voice Phase 1 on top — it snapshots the live clock for free.**

---

## Legend

- [ ] not started  · [~] in progress · [x] done
- 🔴 blocking · 🟡 nice-to-have · 🟢 polish

---

## 0. Pre-flight / Environment

- [x] 🔴 Backend env (see `backend/settings.py`):
  - [x] `PRAHARI_ENABLE_VOICE=true` — master gate (`settings.enable_voice`)
  - [x] `PRAHARI_SARVAM_API_KEY=...` (falls back to `SARVAM_API_KEY`)
  - [ ] `PRAHARI_ENABLE_LLM=true` + provider key (optional; template fallback works without)
  - [x] `PRAHARI_ENABLE_VALKEY=true` + `PRAHARI_VALKEY_URL` (optional; in-process session fallback when off)
- [x] 🔴 `GET /voice/status` returns `{enabled, ready}` — orb gates on `enabled`, mic on `ready`.
- [ ] 🟡 Frontend `.env.local`: `NEXT_PUBLIC_ALLOW_FIXTURES=false` for live demo.
- [x] 🔴 Sarvam langs in UI: `en-IN`, `kn-IN`, `hi-IN`.
- [x] 🔴 `ffmpeg` baked into `Dockerfile.backend` runtime (STT/TTS transcoding).
- [ ] 🟡 Token budget per turn target: **3–8K tokens** (enforced by context rules, §6).

---

## 1. Architecture Recap (build to this)

```
Sarvam STT ─▶ Orchestrator (/voice/turn) ─▶ agent.py tools / command router ─▶ Sarvam TTS
                     │                                   │
              Session memory (D)                   commands[] ─▶ frontend voice-executor
              Ops snapshot (B, cached)                            (Zustand + api.* + router)
              UI snapshot (A, per-turn from FE)
              Tools (C, on demand)
```

**Four context layers (no loss, efficient):**

| Layer | What | Size | Source | Refresh |
|---|---|---|---|---|
| **A — UI snapshot** | pathname, date, shift, drawer, selectedCorridor/incident, map viewport, frameHour, layers, connectionLive **+ replay_clock_t, playing, speed, live_kpis, active_incident_ids[]** | ~0.5KB | frontend → request body | every turn |
| **B — Ops snapshot** | **forward-looking** forecast top-5 + top-5 actions (NOT live KPIs — those come from A) | ~2–5KB | `GET /voice/context` (clock-aware `&t=`) | 30–60s TTL / etag |
| **C — Tools** | forecast, optimize, divert, briefing, corridor detail | on demand | `agent.py` services | per intent |
| **D — Session memory** | last N turns verbatim + rolling summary + **decision log** | grows, compressed | session store (Redis/in-mem) | per turn |

---

## 2. Phase 0 — Foundations (schemas + session store)

### 2.1 Backend schemas
- [x] 🔴 Create `backend/schemas/voice_turn.py`:
  - [ ] `VoiceContextRes` (Layer B, **forward-looking only**): `as_of`, `forecast_top[]`, `top_actions[]`, `unacked_incidents[]`, `etag`. **Live KPIs intentionally NOT here** — they live in Layer A (`live_kpis`) to match the replay clock exactly. Optional `&t=` query → server filters events ≤ `t` if voice ever needs server-side "now".
  - [ ] `UiSnapshot` (Layer A): `pathname`, `date`, `shift`, `drawer`, `drawer_open`, `selected_corridor`, `selected_incident`, `map{lon,lat,zoom,frame_hour,layers}`, `connection_live`, `ops_etag?`.
  - [ ] 🔴 **Live-replay fields** (so voice = what's on screen at clock `t`): `replay_clock_t` (ISO ts), `playing` (bool), `speed` (1/4/16), `live_kpis{coverage_pct,exp_resp_min,units,open_incidents}` (client-computed at `t`), `active_incident_ids[]` (revealed & unresolved at `t`).
  - [ ] `VoiceTurnReq`: `audio_b64`, `language`, `ui_snapshot: UiSnapshot`, `messages?: list`, `session_id?`.
  - [ ] `VoiceCommand` (discriminated union mirror of frontend, see §5.1) — validated server-side.
  - [ ] `VoiceTurnRes`: `transcript`, `intent`, `speak_text`, `commands: list[VoiceCommand]`, `needs_confirm?`, `sources[]`, `session_id`, `mode`, `grounded`.
- [ ] 🔴 Reuse existing `OkResp`, `Problem` from `schemas/common.py`.

### 2.2 Session store
- [x] 🔴 Create `backend/voice/session.py`:
  - [ ] `class VoiceSession` dataclass: `session_id`, `user_id`, `date`, `shift`, `turns[]`, `summary`, `decisions[]`, `pending_confirm`, `ops_snapshot_etag`.
  - [ ] `get(session_id) -> VoiceSession` (create if absent).
  - [ ] `append_turn(sid, role, text, commands?)`.
  - [ ] `set_pending_confirm(sid, cmd, prompt)` / `clear_pending_confirm(sid)`.
  - [ ] `add_decision(sid, {type, id, ts})` — pinned, never summarized away.
  - [ ] `summarize_if_needed(sid, token_budget)` — hierarchical: keep system + decisions + last 4 turns verbatim, compress middle.
  - [ ] Backend: in-process dict (default) → Valkey when `enable_valkey` (reuse `data/cache.py` patterns).
  - [ ] TTL eviction (e.g. 2h idle).
- [ ] 🟡 Unit test: decision log survives summarization; pending_confirm round-trips.

---

## 3. Phase 1 — Layer B: `GET /voice/context` + read-only voice

> First PR. Visual app untouched. Voice immediately useful ("read situation", navigate).

### 3.1 Backend `GET /voice/context`
- [ ] 🔴 Create `backend/services/voice_context_svc.py`:
  - [ ] `build_context(ctx, date, shift) -> dict` composing from EXISTING services (no new data path):
    - [ ] KPIs from `optimize_svc.solve` / `allocation_summary` (coverage_pct, exp_resp_min, units).
    - [ ] `open_incidents` + `unacked_incidents[]` (top 5 + IDs) from incidents source / `alerts_svc`.
    - [ ] `top_actions[]` (top 5 + IDs) from `actions_svc.list_actions`.
    - [ ] `forecast_top[]` (top 5 corridors) from `optimize_svc.demand_for` (same as `_forecast_answer`).
  - [ ] Compute `etag = sha256(canonical(payload))[:16]`.
  - [ ] Cache with `cache_key("voice_context", date=, shift=)`, TTL 30–60s.
- [ ] 🔴 Create `backend/routers/voice_context.py`:
  - [ ] `GET /voice/context?date&shift` → `VoiceContextRes`.
  - [ ] Support `If-None-Match: <etag>` → `304` when unchanged (skip rebuild).
  - [ ] Register router in `main.py` `_include_routers`.
- [ ] 🟡 Test `tests/test_voice_context.py`: shape, etag stability, 304 path.

### 3.2 Frontend Layer A snapshot hook
- [ ] 🔴 Create `frontend/hooks/use-voice-context.ts`:
  - [ ] `useVoiceContext()` reads `ui-store` (date, shift, drawer, selected*), `map-store` (lon/lat/zoom/frameHour/layers), `connectionLive`, `usePathname()`.
  - [ ] 🔴 **Also read replay clock + live state**: `replay_clock_t`, `playing`, `speed` from the replay clock store/`useReplayClock`; `live_kpis` from `kpi-store`; `active_incident_ids[]` from `alert-store` (revealed & unresolved at `t`).
  - [ ] Returns compact `UiSnapshot` object (~0.5KB). **No React tree dump.**
- [ ] 🔴 Add `getVoiceContext(etag?)` to `frontend/lib/api/client.ts` → `GET /voice/context` w/ `If-None-Match`.

### 3.3 Frontend VoiceOrb (FAB, read/navigate only)
- [ ] 🔴 Create `frontend/components/voice/voice-orb.tsx`:
  - [ ] Floating mic button (like Copilot FAB), mount in `components/layout/app-shell.tsx` (global, all pages).
  - [ ] Push-to-talk: hold to record (reuse `useVoiceInput`), release → send.
  - [ ] States: `idle → listening → thinking → speaking → confirm`, visual ring per state.
  - [ ] Language selector: `en-IN / kn-IN / hi-IN`.
  - [ ] Shows live transcript + last `speak_text` (visual backup).
- [ ] 🔴 Phase-1 wiring (NO `/voice/turn` yet): orb calls `POST /voice/stt` → send transcript + UiSnapshot + ctx to a **read/navigate-only** path, get `speak_text`, play via existing `voice-playback.ts` + `POST /voice/tts`.
- [ ] 🔴 Read intents handled client-side or via lightweight endpoint:
  - [ ] "read situation" / "what's happening" → template from **Layer A `live_kpis` + `active_incident_ids[]` (current clock `t`)** + Layer B forecast top (no LLM) → TTS. **Fastest demo path.** Speaks exactly what's on screen at `t`.
  - [ ] "open incidents" / "go to surge" / "show map" → `router.push` + drawer.
- [ ] 🟡 Audit: log `voice.read`, `voice.navigate` via `audit_svc.record`.

### 3.4 Phase-1 acceptance
- [ ] 🔴 Hold mic → "what's the situation?" → orb speaks KPIs + top incident.
- [ ] 🔴 "Open incidents" → route changes, drawer opens, no UI regression.
- [ ] 🔴 Works in `kn-IN` (Kannada) end-to-end.
- [ ] 🔴 Visual dashboard pixel-identical when voice idle.

---

## 4. Phase 2 — Layer D + `POST /voice/turn` (full loop + mutations)

### 4.1 Orchestrator
- [ ] 🔴 Create `backend/voice/orchestrator.py`:
  - [ ] `run_turn(ctx, req: VoiceTurnReq) -> VoiceTurnRes`. Per-turn steps:
    1. [ ] STT: `stt_adapter.transcribe(audio_b64, language)` → transcript.
    2. [ ] Load session (Layer D) via `voice/session.py`.
    3. [ ] Fetch Layer B if stale (`ui_snapshot.ops_etag` vs current etag) else reuse.
    4. [ ] Merge A (request) + B + D into prompt context.
    5. [ ] **Intent router** (extend `agent.detect_intent` + UI intents): `read | navigate | ui_control | query | mutate | clarify`.
    6. [ ] Branch per bucket (§4.2).
    7. [ ] Build `speak_text` (short, ≤150 words, spoken-friendly — NOT raw tool dumps).
    8. [ ] Append turn to session; `summarize_if_needed`.
    9. [ ] Audit `voice.turn` + per `voice.command`.
  - [ ] Return structured `VoiceTurnRes`.
- [ ] 🔴 Create `backend/routers/voice_turn.py`: `POST /voice/turn`, threadpool-wrap blocking STT/agent calls, gate on `voice_disabled()`. Register in `main.py`.

### 4.2 Intent buckets (server)
- [ ] 🔴 `read` ("what's the situation") → Layer B + optional `briefing` tool → `speak_text`, `commands:[]`.
- [ ] 🔴 `navigate` ("open incidents") → `commands:[{type:'navigate',path}]`.
- [ ] 🔴 `ui_control` ("show alerts", "scrub to 6 PM", "show risk layer") → drawer/map/scrubber/layer commands.
- [ ] 🔴 `query` ("forecast for evening shift", "why Tumkur?") → reuse `agent.py` tools (`_forecast/_optimize/_divert/_briefing_answer`); grounded numbers + `sources`. **No duplication.**
- [ ] 🔴 `mutate` ("approve top action", "ack Bellary Road") → HITL 2-step (§4.3).
- [ ] 🔴 `clarify` (ambiguous corridor/action) → ask back, set nothing.

### 4.3 HITL (mutations always two-step)
- [ ] 🔴 Turn 1: detect mutate → resolve target (single match else clarify) → `needs_confirm:{type, id}` stored in session `pending_confirm`; `speak_text` = "Approve assignment for Bellary Road 1? Say confirm or tap."
- [ ] 🔴 Turn 2: "confirm" / "yes" → execute (`commands:[{type:'approve_action'|'ack_incident', confirmed:true}]`) + clear `pending_confirm`.
- [ ] 🔴 Rules table:
  - [ ] Read / explain → execute immediately + speak.
  - [ ] Navigate / open drawer → execute immediately.
  - [ ] Ack incident → one-shot if single unacked match; else "Which one?".
  - [ ] Assign / approve action → **always confirm**.
  - [ ] Override / close corridor → propose → must tap or say "confirm override".
  - [ ] **Publish deployment → NOT via voice** (supervisor UI only).
- [ ] 🔴 Audit `voice.command` with `{transcript, commands, confirmed}`.

### 4.4 Frontend executor
- [ ] 🔴 Create `frontend/lib/voice-executor.ts` — thin dispatcher, **no business logic**:
  - [ ] `navigate` → `router.push(path)`.
  - [ ] `set_drawer` → `useUiStore.setDrawer(mode, open)`.
  - [ ] `map_fly_to` → `useMapStore` viewport.
  - [ ] `set_frame_hour` → `useMapStore.setFrameHour(hour)`.
  - [ ] `toggle_layer` → `useMapStore` layer toggle.
  - [ ] `ack_incident` → `api.ackIncident(id)` (same path as button).
  - [ ] `approve_action` → `api.approveAction(id)` (only if `confirmed`).
  - [ ] `action.override` → `api.overrideAction(id, reason)` (only if `confirmed`).
  - [ ] `confirm.required` → render confirm chip + arm next turn / tap.
- [ ] 🔴 Orb on `/voice/turn` response: run `commands[]` through executor, play `speak_text` audio, render `sources` in Copilot panel/toast.
- [ ] 🔴 Send `ui_snapshot` (Layer A) on **every** turn.

### 4.5 Phase-2 acceptance
- [ ] 🔴 "Assign the first action" → confirm chip + spoken prompt; "Confirm" → `approveAction` fires, toast, spoken "Assigned".
- [ ] 🔴 "Ack Bellary Road" single match → acks; multi-match → asks.
- [ ] 🔴 Audit log shows `voice.turn` + `voice.command` with `confirmed:true`.
- [ ] 🔴 Screen still shows map/queue/audit — voice was just another input.

---

## 5. Phase 3 — UI parity command registry + polish

### 5.1 `VoiceCommand` union (single source of truth)
- [ ] 🔴 `frontend/types/voice.ts`:
```ts
type VoiceCommand =
  | { type: 'navigate'; path: '/' | '/incidents' | '/surge' | string }
  | { type: 'set_drawer'; mode: 'actions' | 'incidents' | 'detail' | 'copilot'; open: boolean }
  | { type: 'map_fly_to'; corridorId: number }
  | { type: 'set_frame_hour'; hour: number }
  | { type: 'toggle_layer'; layer: 'risk' | 'units' | 'incidents' | 'diversions' | 'hoysala' }
  | { type: 'ack_incident'; incidentId: string }
  | { type: 'approve_action'; actionId: string; confirmed?: boolean }
  | { type: 'action.override'; actionId: string; reason: string; confirmed?: boolean }
  | { type: 'confirm.required'; pending: VoiceCommand; prompt: string };
```
- [ ] 🔴 Mirror exactly in `backend/schemas/voice_turn.py` (Pydantic discriminated union) — validate before emit.

### 5.2 Polish
- [ ] 🟢 Streaming STT partials (lower perceived latency).
- [ ] 🟢 Barge-in / interruption ("stop", "repeat").
- [ ] 🟢 Map fly-to animation + time scrubber voice control.
- [ ] 🟢 Redis-backed session + hierarchical summarization for long shifts.
- [ ] 🟢 Offline fallback → keyboard input when STT fails.
- [ ] 🟢 Per-turn observability waterfall: STT ms → ctx assembly → LLM → TTS → executor.

---

## 6. Context Efficiency Rules (enforce throughout)

- [ ] 🔴 Never send full incident/action lists → **top 5 + IDs**; fetch detail on demand.
- [ ] 🔴 Client sends `ops_etag`; server skips rebuild if unchanged (304).
- [ ] 🔴 Tool results stay OUT of conversation history → only summary + decision log persisted.
- [ ] 🔴 Pin immutable facts in `decisions[]` → survive summarization.
- [ ] 🔴 `speak_text` short (≤150 words); full tool output goes to `sources` for screen.
- [ ] 🔴 Prompt caching: static system persona + command schema cached; only variable tail changes.
- [ ] 🔴 Token budget per turn (~3–8K): system+schema ~1.5K (cached) · A ~0.2K · B ~1–3K · D ~1–3K · utterance ~0.1K. Room for one tool result before compress.
- [ ] 🔴 Compaction trigger: when session tokens > ~70% budget → summarize middle, keep system + decisions + recent turns.

---

## 7. Anti-Patterns (do NOT do)

- [ ] ❌ Send entire Zustand + all API data each turn (distraction, cost, latency).
- [ ] ❌ LLM directly calls REST without HITL (unsafe approve/override).
- [ ] ❌ Voice logic separate from `agent.py` (number drift vs Copilot).
- [ ] ❌ Rely on conversation memory for UI state (user navigates silently → model wrong). Use Layer A.
- [ ] ❌ Speak batch per-shift KPIs while screen shows live clock-`t` KPIs → **number drift**. "Now" always from Layer A `live_kpis`.
- [ ] ❌ End-to-end speech model for tool-heavy ops (poor debuggability, weak structured control).
- [ ] ❌ Long TTS of raw forecast tables (summarize for `speak_text`).

---

## 8. Reuse vs Build-New

| Reuse (exists) | Build new |
|---|---|
| `backend/voice/stt.py`, `tts.py` | `backend/voice/orchestrator.py` |
| `routers/voice.py` (`/stt`,`/tts`,`/status`) | `routers/voice_turn.py`, `routers/voice_context.py` |
| `ai/agent.py` tools (forecast/optimize/divert/briefing) | `voice/session.py` (Layer D) |
| `services/*` (optimize, actions, alerts, briefing) | `services/voice_context_svc.py` (Layer B) |
| `voice/scripts.py` (alert/assignment) | `schemas/voice_turn.py` |
| `api.approveAction`, `api.ackIncident` | `lib/voice-executor.ts`, `hooks/use-voice-context.ts` |
| `useVoiceInput`, `voice-playback.ts` | `components/voice/voice-orb.tsx`, `types/voice.ts` |
| `audit_svc` | `voice.turn` / `voice.command` audit events |

---

## 9. File-by-File Checklist

**Backend (new):**
- [x] `backend/schemas/voice_turn.py`
- [x] `backend/voice/session.py`
- [x] `backend/voice/orchestrator.py`
- [x] `backend/services/voice_context_svc.py`
- [x] `backend/routers/voice_context.py`
- [x] `backend/routers/voice_turn.py`
- [x] `backend/tests/test_voice_context.py`, `test_voice_turn.py`

**Backend (edit):**
- [x] `backend/main.py` — register 2 routers.
- [x] `backend/ai/agent.py` — `corridor_answer`, intent router reuse.

**Frontend (new):**
- [x] `frontend/types/voice.ts`
- [x] `frontend/hooks/use-voice-context.ts`
- [x] `frontend/lib/voice-executor.ts`
- [x] `frontend/components/voice/voice-orb.tsx`

**Frontend (edit):**
- [x] `frontend/lib/api/client.ts` — `getVoiceContext`, `voiceTurn`.
- [x] `frontend/components/layout/app-shell.tsx` — mount `<VoiceOrb/>` + `VoiceContextProvider`.
- [x] `frontend/stores/*` — replay setters (`setPlaying`, `setSpeed`, `seekReplay`).

**Config:**
- [ ] `backend/.env` — voice flags + Sarvam key.

---

## 10. Phased Rollout (Gantt)

| Phase | Deliverable | Depends |
|---|---|---|
| 1a | `GET /voice/context` | — |
| 1b | `useVoiceContext` + executor stub | 1a |
| 1c | `VoiceOrb` + read/navigate + TTS | 1b |
| 2a | `POST /voice/turn` + session | 1c |
| 2b | HITL approve/ack + executor `api.*` | 2a |
| 3a | Map commands + streaming STT | 2b |
| 3b | Summarization + Redis | 3a |

---

## 11. Voice Demo Script (live + fixtures)

### Command Center (`/`)

1. [x] **"What's the situation?"** → read intent; speaks Layer A KPIs + forecast top; orb shows transcript + optional **Data as of …** freshness line.
2. [x] **"Open incidents"** → navigate + `set_drawer(incidents)`; route changes, drawer opens.
3. [x] **"What's the risk at Silk Board?"** → query + corridor resolve (`Silk Board` → id 7); `select_corridor` + `map_fly_to`.
4. [x] **"Approve the first action"** → mutate HITL; confirm chip + spoken prompt.
5. [x] **"Confirm"** (voice or tap) → `approve_action` with `confirmed:true`; audit `voice.turn` + `voice.command`.

### Field (`/field`)

1. [x] Set language to **ಕನ್ನಡ (`kn-IN`)**; hold mic → Kannada STT (Saaras codemix).
2. [x] Response plays via inline `audio_b64` (Bulbul TTS) when `include_audio=true`, else `/voice/tts` fallback.

### Offline / fixtures

- BFF `frontend/app/api/py/[...path]/route.ts` serves Layer B fixture with `severity_top`, `clearance_hints`, `hawkes_flags`, `model_card`, `diversion_ready`, `data_as_of`, `t`, stable ETag.
- `If-None-Match` round-trips → **304** through BFF (forwards ETag headers).

---

## 12. Bottom Line

- **Complete context** = Layer A (where) + B (what's happening) + D (what we decided) + C tools on demand. Never stuff whole app into prompt.
- **No context loss** = decision log + hierarchical summarization + ID references + UI snapshot every turn.
- **UI parity** = `commands[]` → `voice-executor.ts` → same Zustand + `api.*` as buttons.
- **Sarvam role** = I/O only; brain stays `agent.py` + services.

---

## 13. Integration Status (2026-06-23)

| Capability | Status | Evidence |
|---|---|---|
| read | working | `orchestrator._build_read_speak_text`, `test_read_intent_orchestrator` |
| navigate | working | `_handle_navigate`, `voice-executor` navigate case |
| ui_control (play/pause/speed/layer/drawer/frame) | working | `SetPlayingCommand`, `SetSpeedCommand`, `SetDrawerCommand`, `SetFrameHourCommand`, `ToggleLayerCommand` |
| query | working | `agent.answer` + `ui_snapshot` (`test_query_intent_passes_ui_snapshot`) |
| corridor (resolve + fly + select) | working | `backend/voice/resolve.py`, `_corridor_fly_commands`, Silk Board → 7 |
| mutate (ack / approve / override) | working | HITL in `_handle_mutate` / `_handle_confirm`; override + ack tests green |
| inline-audio | working | `include_audio` → `tts.synthesize`; orb + field pass `include_audio: true` |
| session-durability | partial | in-process default; optional Valkey (`PRAHARI_ENABLE_VALKEY`) |
| ETag / 304 | working | `voice_context_svc` etag; BFF forwards `If-None-Match`; `test_voice_context_if_none_match_304` |

**Contract source of truth:** `backend/schemas/voice_turn.py` — mirrored in `frontend/types/voice.ts`.

**Tests:** `51 passed` voice pytest (`conda run -n aisehack pytest backend/tests -k voice -q`).

**Pre-existing tsc (out of scope):** `incidents/page.tsx`, `route.ts` alert-settings, `map-container.tsx`, `client.ts`/`normalize.ts` alert thresholds.
