/** Types aligned with FastAPI OpenAPI schemas */

export interface Corridor {
  id: number
  name: string
  lat: number
  lon: number
  zone: string | null
  /** Theme-2 graph features (GET /corridors now includes these) */
  betweenness?: number | null
  dist_bottleneck_km?: number | null
}

export interface ForecastRow {
  corridor_id: number
  lambda_point: number
  lambda_upper: number
  conf: number | null
  basis: string
}

export interface OptimizeRes {
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number | null
  gini: number | null
  basis: string
  proposal: boolean
  date: string
  shift: number
  p: number
  tau: number
  robust: boolean
  status?: string | null
}

export interface StaffingRow {
  corridor_id: number
  shift_id: number
  officers: number
  a_offered: number
  utilization: number
  p_wait: number | null
  basis: string
}

export interface DivertRes {
  closed_corridor: number
  primary: number[]
  alt: number[]
  barricade: Record<string, unknown>
  preempt: number[]
  source: string
  basis: string
  proposal: boolean
}

export interface Incident {
  id: string
  corridor: number
  corridor_name: string | null
  type: string
  tier: string
  ts: string
  risk: number | null
  acked: boolean
}

export interface BriefingOrder {
  corridor_id?: number
  corridor?: string
  text?: string
  units?: number
  detail?: string
}

export interface Briefing {
  summary_text: string
  orders: BriefingOrder[]
  grounded: boolean
  mode: string
  date: string
  shift: number
}

export interface FrameData {
  risk: Record<string, number>
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number
  gini?: number
  diversions?: DivertRes | null
  briefing?: Briefing | null
  baseline_coverage_pct?: number
  baseline_exp_resp_min?: number
}

export interface FramesResponse {
  date: string
  meta: {
    demo_dates: string[]
    shifts: number[]
    p_values: number[]
    default_p: number
    tau_min: number
    summary?: Record<string, unknown>
  }
  shifts: Record<string, { default_p: number; p: Record<string, FrameData> }>
}

export interface InjectRes {
  risk: Record<string, number>
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number | null
  diversions: Record<string, unknown> | null
  injected_corridor: number
  spike_to: number
  date: string
  shift: number
  proposal: boolean
}

export interface SimRes {
  coverage: number
  exp_resp: number | null
  vs_baselines: Record<string, { coverage: number; exp_resp: number | null }>
  date: string
  shift: number
  proposal: boolean
}

export interface ChatResponse {
  text: string
  tool_runs: string[]
  sources: Record<string, unknown>[]
  mode: 'template' | 'llm'
  grounded?: boolean
  retrieval_hits?: number
}

export interface ChatStatusRes {
  enabled: boolean
  ready: boolean
  provider: string
  model: string
}

export interface AuditEntry {
  seq: number
  ts: string
  action: string
  payload: Record<string, unknown>
  hash: string
  prev_hash: string
}

export interface AuditResponse {
  entries: AuditEntry[]
  integrity: boolean
  count: number
}

export interface ModelCard {
  metrics: Record<string, unknown>
  statement: string
  basis: string
  notes: Record<string, string>
}

export interface HoysalaUnit {
  unit_id: string
  corridor_id: number
  lat: number
  lon: number
  status: string
  /** Fixture / UI aliases */
  id?: string
  callsign?: string
}

export interface Integration {
  id: string
  name: string
  status: 'connected' | 'degraded' | 'disconnected'
  last_sync: string
  description: string
  push_queue_pending?: number
  mode?: string
  units?: HoysalaUnit[]
}

export interface IntegrationsResponse {
  integrations: Integration[]
}

export interface ValidationResponse {
  dpdp_statement: string
  intended_use: string
  prohibited_use: string[]
  bias_guardrail: {
    status: string
    checks: string[]
    last_review: string
    reviewer: string
  }
  grounding_policy: string
}

export interface DriftFeature {
  name: string
  psi: number
  status: string
}

export interface DriftResponse {
  data_drift_score: number
  prediction_drift_score: number
  threshold: number
  status: string
  last_retrain: string
  last_check: string
  features: DriftFeature[]
  notes: Record<string, string>
}

export interface RagCitation {
  source: string
  section: string
}

export interface RagResponse {
  answer: string
  citations: RagCitation[]
  confidence: number
  grounded: boolean
  mode: string
}

export interface VoiceSttReq {
  audio_b64: string
  language?: string
  mode?: string
  mime_type?: string
  filename?: string
}

export interface VoiceSttResponse {
  transcript: string
  confidence: number
  language: string
  mode: string
  request_id?: string | null
}

export interface VoiceTtsReq {
  text?: string
  language?: string
  speaker?: string
  script?: 'assignment' | 'alert'
  corridor_name?: string
  units?: number
  tier?: string
}

export interface VoiceTtsResponse {
  audio_b64: string
  text: string
  language: string
  speaker?: string | null
  audio_mime: string
  mode: string
  request_id?: string | null
}

export interface VoiceStatusRes {
  enabled: boolean
  ready: boolean
  stt_model: string
  tts_model: string
  languages: string[]
}

export interface ActionRecommendation {
  id: string
  rank: number
  title: string
  corridor_id: number
  corridor_name: string
  units: number
  eta_min?: number | null
  why: string[]
  confidence: number
  abstain?: boolean
  type?: 'deploy' | 'preposition' | 'watch' | 'divert'
}

export interface ActionsResponse {
  actions: ActionRecommendation[]
  date: string
  shift: number
  p: number
  basis: string
  proposal: boolean
}

export interface CloseCorridorReq {
  date: string
  shift: number
  closed_corridor: number
  p: number
  tau?: number
  robust?: boolean
}

export interface CloseCorridorRes {
  closed_corridor: number
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number
  baseline_coverage_pct: number
  baseline_exp_resp_min: number
  coverage_delta: number
  resp_delta: number
  diversion: DivertRes | null
  basis: string
  proposal: boolean
}

export interface BandobastReq {
  venue?: string
  corridor_id?: number
  venue_corridor?: number
  crowd?: number
  expected_crowd?: number
  event_type: string
  date: string
  shift: number
  p?: number
}

export interface BandobastManpower {
  total_officers: number
  staging_on_venue: number
  perimeter: number
  traffic_control: number
  reserve: number
}

export interface BandobastDiversion {
  primary: number[]
  alt: number[]
  preempt: number[]
  barricade?: Record<string, unknown>
  source?: string
}

export interface BandobastRes {
  event_type: string
  venue_corridor: number
  venue_name: string
  expected_crowd: number
  date: string
  shift: number
  officers_needed: number
  manpower: BandobastManpower
  barricade: Record<string, unknown> | null
  diversion: BandobastDiversion
  staging_placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number | null
  spike_to: number
  medical_notes: string
  exit_notes: string
  proposal: boolean
  basis: string
  order_text?: string
}

export interface AdvisoryReq {
  closed_corridor?: number
  order_text?: string
  date?: string
  shift?: number
}

export interface AdvisoryRes {
  closed_corridor: number
  corridor_name: string | null
  title: string
  text: string
  closures: string[]
  timings: string
  alternates: string[]
  parking: string
  language: string
  proposal: boolean
  /** Legacy alias from live backend before normalization */
  body?: string
  social_ready?: boolean
  channels?: string[]
  hashtags?: string[]
  mode?: 'template' | 'llm'
  basis?: string
}

export interface Hotspot {
  rank: number
  corridor_id: number
  corridor_name: string | null
  lambda_upper: number
  score?: number
}

export interface HotspotsRes {
  hotspots: Hotspot[]
  date: string
  shift: number
  k: number
}

export interface Anomaly {
  corridor_id: number
  corridor_name: string | null
  lambda_upper: number
  median: number
  ratio: number
  severity: AlertTier
  /** UI helpers (fixtures / SSE may include) */
  id?: string
  tier?: AlertTier
  type?: string
  message?: string
  ts?: string
  delta_pct?: number
  drivers?: string[]
}

export interface AnomaliesRes {
  anomalies: Anomaly[]
  date: string
  shift: number
  median_lambda_upper: number
}

export interface ValidationPack {
  forecast_vs_baselines: { method: string; poisson_dev: number; precision_at_5?: number | null }[]
  forecast_calibration: { pred: number; obs: number; n: number }[]
  allocation_pareto: { method: string; coverage_pct: number; exp_resp_min: number }[]
  face_validity_hits: {
    rank: number
    corridor_id: number
    name: string
    mean_lambda_upper: number
    name_matches_chokepoint: boolean
    hosts_known_chokepoint: string | null
  }[]
  allocation_gini: Record<string, unknown>[]
  ablation_table: Record<string, unknown>[]
  /** Merged from model-card in BFF for analytics dashboards */
  metrics?: Record<string, unknown>
  statement?: string
  basis?: string
}

/** GET /corridors/{id}/detail — backend ML payload */
export interface BackendCorridorDetail {
  corridor_id: number
  corridor_name: string | null
  date: string
  shift: number
  history: number[]
  forecast_curve: { hour: string; lambda_point: number; lambda_upper: number }[]
  recent_incidents: Incident[]
  drivers: string[]
  lambda_point: number | null
  lambda_upper: number | null
}

export interface CorridorDetail {
  corridor: Corridor
  forecast: ForecastRow | null
  band: { hour: string; point: number; upper: number; lower: number }[]
  placement: number
  sop_text: string
  incidents_24h: number
}

export interface IntegrationEndpoint {
  name: string
  status: 'connected' | 'degraded' | 'offline'
  mode: 'live' | 'replay' | 'fixture'
  last_sync?: string
}

export interface IntegrationStatus {
  integrations: IntegrationEndpoint[]
}

export type AlertTier = 'watch' | 'warning' | 'critical'

export interface HawkesFlag {
  corridor_id: number
  corridor_name: string | null
  cascade_risk: number
  trigger_corridor: number | null
  flag: boolean
}

export interface HawkesRes {
  flags: HawkesFlag[]
  date: string
  shift: number
  mode: string
}

export interface ClearanceRes {
  corridor_id: number
  corridor_name: string | null
  predicted_clearance_min: number
  cause_group: string | null
  basis: string
  proposal: boolean
}

/** GET /shift-plan — aligned with backend ShiftPlanShift */
export interface ShiftPlanRow {
  corridor_id: number
  corridor_name: string
  current_units: number
  planned_units: number
  planned?: number
  current?: number
  delta: number
  attendance_gap: boolean
  attendance_pct?: number
}

export interface ShiftPlanShift {
  shift: number
  label: string
  hours: string
  rows: ShiftPlanRow[]
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number | null
  relocations: number
  max_relocations: number
  attendance_gaps: number
  approved: boolean
  published: boolean
}

export interface ShiftPlanRes {
  date: string
  shifts: ShiftPlanShift[]
  proposal: boolean
}

/** Client-side deploy view derived from ShiftPlanShift */

export interface ShiftPlanDeployView {
  shift: number
  label: string
  hours: string
  rows: ShiftPlanRow[]
  relocations: number
  max_relocations: number
  attendance_gaps: number
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number | null
  approved: boolean
  published: boolean
}

export interface DraftOrderReq {
  context_type: 'bandobast' | 'diversion' | 'deployment'
  payload: Record<string, unknown>
  date?: string
  shift?: number
}

export interface DraftOrderRes {
  order_text: string
  title: string
  language: string
  proposal: boolean
  basis: string
}

export interface SurgeSignal {
  source: string
  value: number
  baseline: number
  delta_pct: number
  unit?: string
}

export interface SurgeWarning {
  id: string
  event_name: string
  venue_corridor: number
  venue_name: string
  event_date: string
  expected_crowd: number
  risk_score: number
  tier: AlertTier
  signals: SurgeSignal[]
  recommendation: string
}

export interface SurgeRes {
  warnings: SurgeWarning[]
  date: string
  shift: number
  mode: string
  proposal: boolean
}

export interface GreenCorridorReq {
  origin_corridor: number
  dest_corridor: number
  priority: 'vip' | 'ambulance' | 'both'
  conflict_corridor?: number
}

export interface GreenCorridorRes {
  route: number[]
  route_names: string[]
  junctions: string[]
  preempt: number[]
  eta_min: number
  conflict: {
    detected: boolean
    junction?: string
    resolution?: string
    priority?: string
  } | null
  proposal: boolean
  basis: string
}

export interface TriageReq {
  text?: string
  source?: string
  /** UI helpers — composed into text when text omitted */
  incident_id?: string
  description?: string
}

export interface TriageRes {
  incident_type: string
  priority: string
  confidence: number
  summary: string
  proposal: boolean
  /** UI aliases */
  category?: string
  route_to?: string
  suggested_actions?: string[]
  mode?: string
}

export interface VisionVerifyReq {
  image_b64: string
  claim?: string
}

export interface VisionRes {
  verified: boolean
  description: string
  violations: string[]
  confidence: number
  mode: string
}

/** GET /events — one real ASTraM event, replayed at its real time. */
export interface LiveEvent {
  id: string
  corridor_id: number | null
  corridor_name: string
  ts_start: string
  ts_end: string | null
  resolved_at: string | null
  lat: number
  lon: number
  end_lat: number | null
  end_lon: number | null
  type: string
  cause: string | null
  veh_type: string | null
  reason_breakdown: Record<string, number> | string | null
  priority: string | null
  requires_road_closure: boolean
  status: string | null
  zone: string | null
  junction: string | null
  tier: 'critical' | 'high' | 'watch'
}

export interface EventsResponse {
  date: string
  events: LiveEvent[]
}

export interface EventsMeta {
  best_day: string
  dates: string[]
  counts_by_date: Record<string, number>
}

export interface AlertThresholds {
  watch_ratio: number
  warning_ratio: number
  critical_ratio: number
}

export interface AlertSettings {
  thresholds: AlertThresholds
  ack_fatigue_min: number
  channels: string[]
  updated_at?: string
}

/* ─── Theme 2: incident-driven congestion (severity / clearance / post-event) ─── */

/** GET /severity — per-corridor incident severity index */
export interface Severity {
  corridor_id: number
  severity_index: number
  n_events: number
  share_elevated: number
  share_critical: number
}

/** One classified event row in GET /severity/events */
export interface SeverityEvent {
  event_id: string
  corridor_id: number
  pred_class: number
  pred_label: 'low' | 'elevated' | 'critical' | string
  proba_low: number
  proba_elevated: number
  proba_critical: number
  top_drivers: string[]
}

export interface SeverityEventsRes {
  events: SeverityEvent[]
}

/** GET /clearance — expected incident-clearance time per corridor */
export interface ClearanceRow {
  corridor_id: number
  exp_clearance_min: number
  n_events: number
}

/* ─── Post-event analysis report (GET /post-event) ─── */

export interface PostEventForecastCorridor {
  corridor_id: number
  corridor_name?: string | null
  bias?: number
  mae?: number
  [key: string]: unknown
}

export interface PostEventForecast {
  overall: Record<string, unknown>
  per_corridor: PostEventForecastCorridor[]
  under_forecast_corridors: PostEventForecastCorridor[]
  over_forecast_corridors: PostEventForecastCorridor[]
}

export interface PostEventSeverityBreakdown {
  key: string
  n_events: number
  accuracy?: number
  f1?: number
  [key: string]: unknown
}

export interface PostEventSeverity {
  overall: Record<string, unknown>
  by_event_type: PostEventSeverityBreakdown[]
  by_event_cause: PostEventSeverityBreakdown[]
}

export interface PostEventClearanceRow {
  key?: string
  corridor_id?: number
  corridor_name?: string | null
  mae_min?: number
  pred_min?: number
  obs_min?: number
  [key: string]: unknown
}

export interface PostEventClearance {
  overall: Record<string, unknown>
  per_corridor: PostEventClearanceRow[]
  by_cause: PostEventClearanceRow[]
  worst_corridors: PostEventClearanceRow[]
}

export interface PostEventLesson {
  domain: string
  severity: string
  finding: string
  action: string
  rank: number
}

export interface PostEventReport {
  forecast: PostEventForecast
  severity: PostEventSeverity
  clearance: PostEventClearance
  lessons: PostEventLesson[]
}

/* ─── Model-card calibration (GET /model-card/calibration) ─── */

export interface CalibrationBin {
  mean_pred_recal: number
  mean_obs: number
}

export interface Calibration {
  bin_table: CalibrationBin[]
  bin_mae_before: number
  bin_mae_after: number
  slope_before: number
  slope_after: number
}

/** GET /diversions — precomputed detour bundles keyed by corridor id */
export interface DiversionEntry {
  primary: number[]
  alt: number[]
  preempt: number[]
  barricade?: Record<string, unknown>
  src?: number
  dst?: number
  stretch_min?: number
}

export type DiversionsRes = Record<string, DiversionEntry>

/** GET /allocation — coverage plan rows */
export interface AllocationRow {
  corridor_id: number
  units: number
  covered: boolean
  exp_resp_min: number
}