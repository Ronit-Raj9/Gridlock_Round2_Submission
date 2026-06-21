export type ShiftId = 1 | 2 | 3

export interface Corridor {
  id: number
  name: string
  lat: number
  lon: number
  zone: string | null
}

export interface ForecastRow {
  corridor_id: number
  lambda_point: number
  lambda_upper: number
  conf: number | null
  basis: string
}

export interface OptimizeReq {
  date?: string | null
  shift: ShiftId
  p: number
  tau: number
  robust: boolean
  vuln?: number | null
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

export interface DivertReq {
  closed_corridor: number
  src?: number | null
  dst?: number | null
}

export interface DivertRes {
  closed_corridor: number
  primary: number[]
  alt: number[]
  barricade: Record<string, unknown>
  preempt: number[]
  src?: number | null
  dst?: number | null
  source: string
  basis: string
  proposal: boolean
}

export interface SimRes {
  coverage_pct: number
  exp_resp_min: number
  vs_baselines: { coverage_pct: number; exp_resp_min: number }
}

export interface Incident {
  id: string
  corridor: number
  corridor_name: string | null
  type: string
  tier: 'critical' | 'high' | 'watch'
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

export interface FrameValue {
  risk: Record<string, number>
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number
  diversions: DivertRes | null
  briefing: Briefing | null
}

export interface FramesMeta {
  demo_dates: string[]
  shifts: number[]
  p_values: number[]
  default_p: number
  tau_min: number
}

export interface ActionRecommendation {
  id: string
  rank: number
  title: string
  corridor_id: number
  corridor_name: string
  why: string[]
  confidence: number
  type: 'deploy' | 'preposition' | 'watch' | 'divert'
}

export interface KpiSnapshot {
  coverage_pct: number
  coverage_delta: number
  exp_resp_min: number
  resp_delta: number
  units: number
  open_incidents: number
}

export type DrawerMode = 'actions' | 'detail' | 'copilot' | 'incidents' | null

export interface DemoUser {
  id: string
  name: string
  email: string
  role: 'operator' | 'inspector' | 'acp' | 'dcp'
  division: string
  badge: string
}