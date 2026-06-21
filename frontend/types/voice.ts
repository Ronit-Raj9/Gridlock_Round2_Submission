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
  corridor_name?: string | null
  lambda_point?: number
  lambda_upper?: number
}

export interface UnackedIncidentRef {
  id: string
  corridor?: number
  corridor_name?: string | null
  type?: string
  tier?: string
}

/** Layer B — forward-looking ops snapshot (NOT live KPIs; those live in Layer A). */
export interface VoiceContextRes {
  as_of: string
  forecast_top: ForecastTopItem[]
  top_actions: ActionRecommendation[]
  unacked_incidents: UnackedIncidentRef[]
  etag: string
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
}

/** HITL pending confirmation returned when a mutate intent needs a second turn. */
export interface NeedsConfirm {
  type: 'approve_action' | 'ack_incident' | 'action_override' | 'close_corridor'
  id: string
  prompt?: string
}

/** Leaf commands that may appear inside confirm_required.pending (validated server-side). */
export type VoiceCommandLeaf =
  | { type: 'navigate'; path: string }
  | { type: 'set_drawer'; mode: Exclude<DrawerMode, null>; open: boolean }
  | { type: 'map_fly_to'; corridor_id: number }
  | { type: 'set_frame_hour'; hour: number }
  | { type: 'toggle_layer'; layer: MapLayer }
  | { type: 'ack_incident'; incident_id: string }
  | { type: 'approve_action'; action_id: string; confirmed?: boolean }
  | { type: 'action_override'; action_id: string; reason: string; confirmed?: boolean }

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
}