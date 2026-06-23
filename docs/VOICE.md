# Praharī Voice Control

Authoritative reference for the voice-control stack. Contract source of truth:
`backend/schemas/voice_turn.py` ↔ `frontend/types/voice.ts` (guarded by
`backend/tests/test_voice_contract_conformance.py`).

---

## 1. Architecture — four context layers

```
Mic capture → Sarvam STT → POST /voice/turn (orchestrator) → commands[] → voice-executor → TTS
                                    │
              Layer A (UiSnapshot, client → every turn)
              Layer B (VoiceContextRes, GET /voice/context, cached)
              Layer C (agent.py tools, on demand per query intent)
              Layer D (VoiceSession, Valkey or in-process)
```

| Layer | Role | Key files |
|-------|------|-----------|
| **A — UI snapshot** | Replay clock, live KPIs, map viewport, drawer, selection | `frontend/hooks/use-voice-context.ts` (`buildVoiceSnapshot`), `backend/schemas/voice_turn.py` (`UiSnapshot` L44–65) |
| **B — Ops snapshot** | Forward-looking forecast, top actions, ML signals (not live KPIs) | `backend/services/voice_context_svc.py`, `backend/routers/voice_context.py`, `frontend/hooks/use-voice-context.ts` (`useVoiceContext` query) |
| **C — Tools** | Grounded forecast/optimize/divert/briefing answers | `backend/ai/agent.py` (`answer`), called from `backend/voice/orchestrator.py` |
| **D — Session** | Turn history, pending HITL, decision log | `backend/voice/session.py` (`VoiceSession` L44–55) |

**Principle:** Sarvam = ears + mouth only (`backend/voice/stt.py`, `backend/voice/tts.py`, shared HTTP in `backend/voice/sarvam_http.py`). Brain = `backend/voice/orchestrator.py` + `backend/voice/intent.py`. Hands = `frontend/lib/voice-executor.ts` (same Zustand + `api.*` as buttons).

---

## 2. Command catalog (26 leaf + `confirm_required`)

All leaf types are in `_VOICE_COMMAND_LEAVES` (`backend/schemas/voice_turn.py` L278–305).
HITL = human-in-the-loop confirm required before executor runs the mutation.

| `type` | Fields | Action | HITL? |
|--------|--------|--------|-------|
| `navigate` | `path` | `router.push(path)` | No |
| `set_drawer` | `mode`, `open` | `ui-store.setDrawer` | No |
| `map_fly_to` | `corridor_id` | Map viewport to corridor | No |
| `select_corridor` | `corridor_id` | `ui-store.setSelectedCorridor` | No |
| `set_frame_hour` | `hour` (0–23) | Scrub replay to whole hour | No |
| `toggle_layer` | `layer` | Toggle map layer | No |
| `set_layer` | `layer`, `visible` | Set map layer on/off | No |
| `set_playing` | `playing` | Replay play/pause | No |
| `set_speed` | `speed` (1/4/16) | Replay speed | No |
| `set_date` | `date` (YYYY-MM-DD) | `ui-store.setDate` | No |
| `set_shift` | `shift` (1/2/3) | `ui-store.setShift` | No |
| `restart_replay` | — | Reset replay clock | No |
| `seek_replay_t` | `t` (ISO minute) | Seek replay to timestamp | No |
| `select_incident` | `incident_id` | `ui-store.setSelectedIncident` | No |
| `ack_incident` | `incident_id` | `api.ackIncident` | Yes (single-match may skip prompt) |
| `approve_action` | `action_id`, `confirmed?` | `api.approveAction` | Yes |
| `action_override` | `action_id`, `reason`, `confirmed?` | `api.overrideAction` | Yes |
| `close_corridor` | `corridor_id`, `confirmed?` | `api.closeCorridor` | Yes |
| `draft_advisory` | `corridor_id`, `confirmed?` | `api.draftAdvisory` | Yes |
| `inject_scenario` | `kind`, `corridor_id?`, `confirmed?` | `api.injectScenario` | Yes |
| `publish_plan` | `confirmed?` | `api.publishPlan` | Yes |
| `generate_bandobast` | — | `api.generateBandobast` | No |
| `draft_order` | `corridor_id?` | `api.draftOrder` | No |
| `approve_briefing` | `confirmed?` | Briefing approve | Yes |
| `triage_incident` | `incident_id` | `api.triage` | No |
| `vision_verify` | `incident_id` | `api.visionVerify` | No |
| `confirm_required` | `pending`, `prompt` | UI confirm chip; wraps pending leaf | — |

Intent classification: `backend/voice/intent.py` (`classify` L80+, `Intent` enum L25–57).
Command emission: `backend/voice/orchestrator.py` handlers + `_start_hitl` (L189–204).

---

## 3. Turn lifecycle

1. **Capture** — `frontend/hooks/use-voice-input.ts` records audio; `VoiceOrb` (`frontend/components/voice/voice-orb.tsx`) or Field page triggers turn.
2. **STT** — `orchestrator.run_turn` calls `stt_adapter.transcribe` (`backend/voice/orchestrator.py` ~L560).
3. **Snapshot** — Client sends `UiSnapshot` (Layer A) on every request; server optionally refreshes Layer B via `voice_context_svc.build_context` (`orchestrator._fetch_ops_context` L176–181).
4. **Intent** — `intent.classify(transcript, has_pending)` → bucket via `intent_bucket` / `detect_voice_intent`.
5. **Command emit** — Handler returns `VoiceCommand[]`, optional `NeedsConfirm`, `confirm_prompt` (L693–701).
6. **Executor** — `frontend/hooks/use-voice-turn.ts` → `executeVoiceCommands` in `frontend/lib/voice-executor.ts` (switch L113+).
7. **TTS** — `speak_text` played via `frontend/lib/voice-playback.ts`; optional inline `audio_b64` when `include_audio=true`.

Session updated each turn: `voice_session.append_turn`, `set_pending_confirm` / `clear_pending_confirm`.

---

## 4. HITL confirm flow

**Mutations** set `needs_confirm` on turn 1 (`NeedsConfirm` in `voice_turn.py` L339–351).

- Turn 1: orchestrator `_start_hitl` stores pending in session (L197–199), emits `confirm_required` command, sets `confirm_prompt` (L693).
- Turn 2 (voice): user says "confirm" → `_handle_confirm` (L207+) emits underlying command with `confirmed: true`.
- **Tap confirm**: `POST /voice/confirm` (`backend/routers/voice.py` L182–218) with `{session_id, decision: "confirm"|"cancel"}` clears backend pending and returns commands.
- Frontend sync: `useVoiceTurn.applyConfirm` (`frontend/hooks/use-voice-turn.ts` L83–105) runs executor then calls `api.voiceConfirm`.
- Field PWA: same hook with confirm panel (`frontend/app/(app)/field/page.tsx`).

`NeedsConfirm.type` literals (8): `approve_action`, `ack_incident`, `action_override`, `close_corridor`, `draft_advisory`, `inject_scenario`, `publish_plan`, `approve_briefing`.

---

## 5. Critical fixes (C1–C10)

| ID | Issue | Where fixed |
|----|-------|-------------|
| **C1** | TTS 502 killed whole turn | `orchestrator.run_turn` catches `SarvamTtsError`, returns 200 + null audio + commands intact (L690–691) |
| **C2** | Replay cache collision + string timestamp compare | `voice_context_svc._normalize_replay_t` (L33–41), `_incidents_as_of` aware datetime (L58+) |
| **C3** | Tap-confirm desync / double-approve | `POST /voice/confirm` (`routers/voice.py` L182+), `use-voice-turn.ts` `applyConfirm` L91–92 |
| **C4** | Substring intent false positives | `intent._word_in` / `_mentions` whole-word matching (`intent.py` L12–18); pending guard in orchestrator (L578+) |
| **C5** | Fixture mode hid voice orb | `fixtures.getVoiceStatusFixture` returns `enabled: true` (`fixtures.ts` L603–610) |
| **C6** | Field PWA had no HITL | Field page uses `useVoiceTurn` + confirm UI (shared with orb) |
| **C7** | Session split-brain (Valkey + memory) | Single store mode at startup (`session.py` L66–96, docstring L1–7) |
| **C8** | Static ML shown as live | `voice_context_svc._data_as_of` clamps to artifact mtimes + `ctx.loaded_at` (L44–55) |
| **C9** | KPI frame-less fallback drift | `syncReplaySnapshot` + `kpi-store.display_kpis` null until ready (`use-voice-context.ts` L59–91, `kpi-store.ts` L11) |
| **C10** | Contract drift backend↔frontend | `voice_turn.py` union + `frontend/types/voice.ts` mirror; conformance test |

---

## 6. Sarvam config + Valkey session

**Env** (`backend/settings.py`):

| Variable | Purpose |
|----------|---------|
| `PRAHARI_ENABLE_VOICE` | Master gate (`enable_voice`, default false) |
| `PRAHARI_SARVAM_API_KEY` / `SARVAM_API_KEY` | Sarvam auth |
| `PRAHARI_SARVAM_STT_MODEL` | Default `saaras:v3` |
| `PRAHARI_SARVAM_TTS_MODEL` | Default `bulbul:v3` |
| `PRAHARI_ENABLE_VALKEY` | Redis/Valkey session backend |
| `PRAHARI_VALKEY_URL` | Default `redis://localhost:6379` |

Readiness: `settings.voice_ready` (L119–121) = enabled + key present.  
Status endpoint: `GET /voice/status` (`routers/voice.py` L93–101).

**Session model** (`session.py`): key prefix `voice:session:{id}` (L26); TTL 2h (L23); `pending_confirm` shape `{"cmd": {...}, "prompt": "..."}`; no dual-write when Valkey enabled.

---

## 7. Fixture / offline mode

- BFF: `frontend/app/api/py/[...path]/route.ts` — on backend failure, serves fixtures when `NEXT_PUBLIC_ALLOW_FIXTURES=true`.
- Voice status fixture: `enabled: true`, `ready: true` (`fixtures.ts` L603–610) so orb renders offline.
- Layer B fixture: `buildVoiceContextFixture` includes `severity_top`, `clearance_hints`, `hawkes_flags`, `model_card`, `diversion_ready`, `data_as_of`, `t`, ETag 304 support (`route.ts` L340–354).
- Backend contest mode: artifacts + template AI, no Sarvam key required for non-voice paths; voice routes return 503 without `PRAHARI_ENABLE_VOICE` + key.

---

## 8. Adding a new command

1. **Schema** — Add Pydantic leaf model + append to `_VOICE_COMMAND_LEAVES` in `backend/schemas/voice_turn.py`.
2. **Types** — Add variant to `VoiceCommandLeaf` in `frontend/types/voice.ts`.
3. **Intent** — Add `Intent` + rule in `backend/voice/intent.py` (`classify` rule table).
4. **Orchestrator** — Emit command in `backend/voice/orchestrator.py` handler; if mutation, wire HITL + `NeedsConfirm.type` if needed.
5. **Executor** — Add `case` in `frontend/lib/voice-executor.ts` `executeOne`.
6. **Tests** — Parametrize in `backend/tests/test_voice_commands.py`; run conformance test.

If the command needs confirm: extend `NeedsConfirm.type` Literal in both schema files, add to `HITL_CONFIRM_TYPES` in `voice-executor.ts` (L25–33).

---

## 9. Verification

```bash
# Contract parity (hermetic)
conda run -n aisehack pytest backend/tests/test_voice_contract_conformance.py -q

# E2E smoke (TestClient, mocked Sarvam)
conda run -n aisehack pytest backend/tests/test_voice_smoke.py -q
conda run -n aisehack python scripts/voice_smoke.py

# Full voice suite
conda run -n aisehack pytest backend/tests -k voice -q
```

**Contract counts:** 26 leaf command types + `confirm_required` = 27 total `VoiceCommand` discriminators on both sides.
