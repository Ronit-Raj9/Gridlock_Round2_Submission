import type { ActionRecommendation } from '@/types/api'
import type { DrawerMode, ShiftId } from '@/types/domain'

/** Replay scrubber speed multiplier (matches command-center TimeScrubber). */
export type ReplaySpeed = 1 | 4 | 16

export type VoiceLanguage = 'en-IN' | 'kn-IN' | 'hi-IN' | (string & {})

export type MapLayer = 'risk' | 'units' | 'incidents' | 'diversions' | 'hoysala'

/** Client-computed KPIs at replay clock `t` (Layer A — matches on-screen values). */
export interface LiveKpis {
  coverage_pct: number | null
  exp_resp_min: number | null
  units: number | null
  open_incidents: number | null
}

export interface UiSnapshotMap {
  lon: number
  lat: number
  zoom: number
  frame_hour: number
  layers: Record<MapLayer, boolean>
}

/** Layer A — compact UI + replay state sent on every voice turn (~0.5KB). */
export interface UiSnapshot {
  pathname: string
  date: string
  shift: ShiftId
  drawer: DrawerMode
  drawer_open: boolean
  selected_corridor: number | null
  selected_incident: string | null
  map: UiSnapshotMap
  connection_live: boolean
  ops_etag?: string
  /** ISO-8601 timestamp at current replay clock position. */
  replay_clock_t: string | null
  playing: boolean
  speed: ReplaySpeed
  live_kpis: LiveKpis
  /** Unacked incidents visible at current replay clock `t`. */
  active_incident_ids: string[]
}

export interface ForecastTopItem {
  corridor_id: number
  corridor_name: string
  predicted: number
}

export interface SeverityTopItem {
  corridor_id: number
  corridor_name: string
  severity_index: number
  share_elevated?: number | null
}

export interface ClearanceHintItem {
  corridor_id: number
  corridor_name: string
  exp_clearance_min: number
}

export interface HawkesFlagItem {
  corridor_id: number
  corridor_name: string
  cascade_score: number
}

export interface VoiceModelCard {
  picp_0_90?: number | null
  precision_at_k?: number | null
  pai?: number | null
  poisson_dev?: number | null
  severity_f1?: number | null
  clearance_mae_min?: number | null
}

/** Layer B unacked incident row (mirrors backend UnackedIncidentItem). */
export interface UnackedIncidentRef {
  id: string
  corridor_id: number
  corridor_name?: string | null
  tier: string
  ts: string
}

/** Layer B — forward-looking ops snapshot (NOT live KPIs; those live in Layer A). */
export interface VoiceContextRes {
  as_of: string
  forecast_top: ForecastTopItem[]
  top_actions: ActionRecommendation[]
  unacked_incidents: UnackedIncidentRef[]
  etag: string
  severity_top: SeverityTopItem[]
  clearance_hints: ClearanceHintItem[]
  hawkes_flags: HawkesFlagItem[]
  model_card: VoiceModelCard | null
  diversion_ready: number[]
  data_as_of: string
  t: string | null
}

export type VoiceContextResult =
  | { notModified: true }
  | { notModified: false; data: VoiceContextRes }

export interface VoiceTurnMessage {
  role: 'user' | 'assistant' | 'system'
  content: string
}

export interface VoiceTurnReq {
  audio_b64: string
  language: VoiceLanguage
  mime_type?: string
  ui_snapshot: UiSnapshot
  messages?: VoiceTurnMessage[]
  session_id?: string
  include_audio?: boolean
}

/** HITL pending confirmation returned when a mutate intent needs a second turn. */
export interface NeedsConfirm {
  type:
    | 'approve_action'
    | 'ack_incident'
    | 'action_override'
    | 'close_corridor'
    | 'draft_advisory'
    | 'inject_scenario'
    | 'publish_plan'
    | 'approve_briefing'
  id: string
  prompt?: string
}

/** Scenario injection kinds (validated server-side). */
export type InjectScenarioKind = 'rally' | 'concert' | 'vip' | 'protest'

/** Leaf commands that may appear inside confirm_required.pending (validated server-side). */
export type VoiceCommandLeaf =
  | { type: 'navigate'; path: string }
  | { type: 'set_drawer'; mode: Exclude<DrawerMode, null>; open: boolean }
  | { type: 'map_fly_to'; corridor_id: number }
  | { type: 'select_corridor'; corridor_id: number }
  | { type: 'set_frame_hour'; hour: number }
  | { type: 'toggle_layer'; layer: MapLayer }
  | { type: 'set_playing'; playing: boolean }
  | { type: 'set_speed'; speed: ReplaySpeed }
  | { type: 'ack_incident'; incident_id: string }
  | { type: 'approve_action'; action_id: string; confirmed?: boolean }
  | { type: 'action_override'; action_id: string; reason: string; confirmed?: boolean }
  | { type: 'set_date'; date: string }
  | { type: 'set_shift'; shift: 1 | 2 | 3 }
  | { type: 'restart_replay' }
  | { type: 'seek_replay_t'; t: string }
  | { type: 'select_incident'; incident_id: string }
  | { type: 'set_layer'; layer: MapLayer; visible: boolean }
  | { type: 'close_corridor'; corridor_id: number; confirmed?: boolean }
  | { type: 'draft_advisory'; corridor_id: number; confirmed?: boolean }
  | {
      type: 'inject_scenario'
      kind: InjectScenarioKind
      corridor_id?: number
      confirmed?: boolean
    }
  | { type: 'publish_plan'; confirmed?: boolean }
  | { type: 'generate_bandobast' }
  | { type: 'draft_order'; corridor_id?: number }
  | { type: 'approve_briefing'; confirmed?: boolean }
  | { type: 'triage_incident'; incident_id: string }
  | { type: 'vision_verify'; incident_id: string }

export type VoiceCommand =
  | VoiceCommandLeaf
  | { type: 'confirm_required'; pending: VoiceCommandLeaf; prompt: string }

export interface VoiceTurnRes {
  transcript: string
  intent: string
  speak_text: string
  commands: VoiceCommand[]
  needs_confirm?: NeedsConfirm
  /** Spoken HITL prompt when `needs_confirm` is set. */
  confirm_prompt?: string
  sources: Record<string, unknown>[]
  session_id: string
  mode: string
  grounded: boolean
  audio_b64?: string
  audio_mime?: string
  data_as_of?: string
}
