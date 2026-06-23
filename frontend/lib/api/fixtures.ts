import {
  BAU_BASELINE,
  DEFAULT_DATE,
  DEFAULT_P,
  DEFAULT_SHIFT,
  DEFAULT_TAU,
  MODEL_METRICS,
  PRAHARI_BASELINE,
} from '@/config/constants'
import { WHY_DRIVERS } from '@/config/presets'
import type {
  ActionRecommendation,
  ActionsResponse,
  Briefing,
  CloseCorridorRes,
  Corridor,
  CorridorDetail,
  DivertRes,
  ForecastRow,
  Hotspot,
  Incident,
  IntegrationStatus,
  OptimizeRes,
  StaffingRow,
  ValidationPack,
  Severity,
  SeverityEvent,
  SeverityEventsRes,
  ClearanceRow,
  PostEventReport,
  Calibration,
  DiversionsRes,
  AllocationRow,
} from '@/types/api'
import type { FrameValue, KpiSnapshot, ShiftId, SimRes } from '@/types/domain'

export const DEMO_USER = {
  id: 'demo-dcp',
  name: 'ACP Rajesh Kumar',
  email: 'rajesh.kumar@btp.gov.in',
  role: 'dcp' as const,
  division: 'Traffic North',
  badge: 'DCP',
}

export const CORRIDORS: Corridor[] = [
  { id: 0, name: 'Airport New South Road', lat: 13.0289793, lon: 77.632317, zone: 'North Zone 1' },
  { id: 1, name: 'Bannerghata Road', lat: 12.9002201, lon: 77.5999566, zone: 'South Zone 2' },
  { id: 2, name: 'Bellary Road 1', lat: 13.0145678, lon: 77.5848282, zone: 'North Zone 2' },
  { id: 3, name: 'Bellary Road 2', lat: 13.099055, lon: 77.5989498, zone: 'North Zone 2' },
  { id: 4, name: 'CBD 1', lat: 12.9808082, lon: 77.6074055, zone: 'Central Zone 2' },
  { id: 5, name: 'CBD 2', lat: 12.9830282, lon: 77.5963514, zone: 'Central Zone 2' },
  { id: 6, name: 'Hennur Main Road', lat: 13.0413382, lon: 77.6249258, zone: 'North Zone 1' },
  { id: 7, name: 'Hosur Road', lat: 12.9136557, lon: 77.6250255, zone: 'South Zone 2' },
  { id: 8, name: 'IRR (Thanisandra road)', lat: 12.931692, lon: 77.623006, zone: 'South Zone 2' },
  { id: 9, name: 'Magadi Road', lat: 12.9874824, lon: 77.5187908, zone: 'West Zone 1' },
  { id: 10, name: 'Mysore Road', lat: 12.9619287, lon: 77.5660416, zone: 'Central Zone 2' },
  { id: 11, name: 'ORR East 1', lat: 12.926154, lon: 77.676723, zone: 'East Zone 1' },
  { id: 12, name: 'ORR East 2', lat: 12.9695047, lon: 77.7006104, zone: 'East Zone 1' },
  { id: 13, name: 'ORR North 1', lat: 13.0265926, lon: 77.6364998, zone: 'North Zone 1' },
  { id: 14, name: 'ORR North 2', lat: 13.0436247, lon: 77.5539633, zone: 'North Zone 2' },
  { id: 15, name: 'ORR West 1', lat: 12.9173176, lon: 77.5643738, zone: 'South Zone 1' },
  { id: 16, name: 'Old Airport Road', lat: 12.9592719, lon: 77.6546997, zone: 'Central Zone 1' },
  { id: 17, name: 'Old Madras Road', lat: 12.9789117, lon: 77.6263649, zone: 'Central Zone 1' },
  { id: 18, name: 'Tumkur Road', lat: 13.0320329, lon: 77.5347102, zone: 'West Zone 1' },
  { id: 19, name: 'Varthur Road', lat: 12.9562851, lon: 77.7156669, zone: 'East Zone 1' },
  { id: 20, name: 'West of Chord Road', lat: 12.9848941, lon: 77.5490744, zone: 'West Zone 2' },
]

const RISK_SEED = [3.2, 2.1, 4.8, 3.9, 6.2, 5.4, 2.8, 4.1, 3.5, 2.4, 5.8, 4.6, 3.7, 4.2, 3.1, 2.9, 4.9, 5.1, 3.3, 4.4, 2.6]

function lambdaFor(corridorId: number, shift: ShiftId, date: string): { point: number; upper: number } {
  const base = RISK_SEED[corridorId] ?? 2.5
  const shiftBoost = shift === 2 ? 1.15 : shift === 3 ? 0.9 : 1.0
  const dateBoost = date.endsWith('08') ? 1.1 : 1.0
  const point = base * shiftBoost * dateBoost
  return { point, upper: point * 1.35 }
}

export function getForecast(date: string, shift: ShiftId): ForecastRow[] {
  return CORRIDORS.map((c) => {
    const { point, upper } = lambdaFor(c.id, shift, date)
    return {
      corridor_id: c.id,
      lambda_point: Number(point.toFixed(3)),
      lambda_upper: Number(upper.toFixed(3)),
      conf: MODEL_METRICS.picp,
      basis: 'LEARNED',
    }
  }).sort((a, b) => b.lambda_upper - a.lambda_upper)
}

export function getOptimize(
  date: string,
  shift: ShiftId,
  p: number,
  tau: number,
  robust: boolean,
): OptimizeRes {
  const forecast = getForecast(date, shift)
  const demand = forecast.map((f) => (robust ? f.lambda_upper : f.lambda_point))
  const totalDemand = demand.reduce((s, v) => s + v, 0)
  const placement: Record<string, number> = {}
  let remaining = p

  const ranked = [...forecast].sort((a, b) => {
    const da = robust ? a.lambda_upper : a.lambda_point
    const db = robust ? b.lambda_upper : b.lambda_point
    return db - da
  })

  for (const row of ranked) {
    if (remaining <= 0) break
    const d = robust ? row.lambda_upper : row.lambda_point
    const share = Math.max(1, Math.round((d / totalDemand) * p))
    const units = Math.min(share, remaining)
    if (units > 0) placement[String(row.corridor_id)] = units
    remaining -= units
  }
  if (remaining > 0) {
    const top = String(ranked[0].corridor_id)
    placement[top] = (placement[top] ?? 0) + remaining
  }

  const coverage = Math.min(98, 48 + p * 2.3 + (robust ? 4 : 0))
  const resp = Math.max(5.5, 14 - p * 0.32 - tau * 0.15)

  return {
    placement,
    coverage_pct: Number(coverage.toFixed(1)),
    exp_resp_min: Number(resp.toFixed(1)),
    gini: Number((0.24 - p * 0.003).toFixed(2)),
    basis: 'LEARNED+PRESCRIBED',
    proposal: true,
    date,
    shift: shift - 1,
    p,
    tau,
    robust,
    status: 'optimal',
  }
}

export function getStaffing(date: string, shift: ShiftId): StaffingRow[] {
  const opt = getOptimize(date, shift, DEFAULT_P, DEFAULT_TAU, true)
  return CORRIDORS.map((c) => {
    const officers = opt.placement[String(c.id)] ?? 0
    const util = officers > 0 ? 0.55 + officers * 0.04 : 0
    return {
      corridor_id: c.id,
      shift_id: shift - 1,
      officers,
      a_offered: lambdaFor(c.id, shift, date).upper,
      utilization: Number(Math.min(0.95, util).toFixed(2)),
      p_wait: officers > 0 ? Number((0.25 - officers * 0.02).toFixed(2)) : null,
      basis: 'PRESCRIBED',
    }
  }).filter((r) => r.officers > 0)
}

function ircBarricadeSpec(closedCorridor: number, priority = 2) {
  const s = priority === 1 ? 2 : priority === 2 ? 1.5 : 1
  return {
    basis: 'IRC SP:55',
    corridor: closedCorridor,
    priority,
    zones: ['advance_warning', 'taper', 'buffer', 'work', 'termination'],
    devices: {
      type_III: Math.round(4 * s),
      cones: Math.round(12 * s),
      drums: Math.round(6 * s),
      signs: Math.round(5 * s),
      flagmen: Math.round(2 * s),
      night_lanterns: Math.round(8 * s),
    },
  }
}

export function getDivert(closedCorridor: number): DivertRes {
  const alt1 = [(closedCorridor + 1) % 21, (closedCorridor + 3) % 21, (closedCorridor + 5) % 21]
  return {
    closed_corridor: closedCorridor,
    primary: [closedCorridor, (closedCorridor + 2) % 21, (closedCorridor + 4) % 21],
    alt: alt1,
    barricade: ircBarricadeSpec(closedCorridor, 1),
    preempt: [(closedCorridor + 1) % 21, (closedCorridor + 3) % 21, (closedCorridor + 6) % 21, (closedCorridor + 8) % 21],
    source: 'precomputed',
    basis: 'PRESCRIBED (rule-based detour + IRC SP:55)',
    proposal: true,
  }
}

export function getIncidents(date: string, shift: ShiftId): Incident[] {
  const forecast = getForecast(date, shift)
  const top = forecast.slice(0, 6)
  const startHour = shift === 1 ? 6 : shift === 2 ? 14 : 22

  return top.map((f, i) => {
    const tier = f.lambda_upper >= 6 ? 'critical' : f.lambda_upper >= 3 ? 'high' : 'watch'
    const hour = startHour + i * 1.2
    const h = Math.floor(hour)
    const m = Math.floor((hour % 1) * 60)
    return {
      id: `inc-${date}-${shift}-${f.corridor_id}`,
      corridor: f.corridor_id,
      corridor_name: CORRIDORS[f.corridor_id]?.name ?? null,
      type: tier === 'critical' ? 'Breakdown' : tier === 'high' ? 'Waterlogging' : 'Signal fail',
      tier,
      ts: `${date}T${String(h).padStart(2, '0')}:${String(m).padStart(2, '0')}:00Z`,
      risk: f.lambda_upper,
      acked: false,
    }
  })
}

export function getBriefing(date: string, shift: ShiftId): Briefing {
  const opt = getOptimize(date, shift, DEFAULT_P, DEFAULT_TAU, true)
  const top = getForecast(date, shift).slice(0, 3)
  return {
    summary_text: `${DEFAULT_P} units across 21 corridors; priority ${top.map((t) => CORRIDORS[t.corridor_id].name).join(', ')}.`,
    orders: top.map((t) => ({
      corridor_id: t.corridor_id,
      corridor: CORRIDORS[t.corridor_id].name,
      units: opt.placement[String(t.corridor_id)] ?? 2,
      detail: `Deploy ${opt.placement[String(t.corridor_id)] ?? 2} officers; watch ${shift === 2 ? '18:00–20:00' : 'peak'} surge`,
    })),
    grounded: true,
    mode: 'template',
    date,
    shift: shift - 1,
  }
}

export function getFrame(date: string, shift: ShiftId, p = DEFAULT_P): FrameValue {
  const forecast = getForecast(date, shift)
  const opt = getOptimize(date, shift, p, DEFAULT_TAU, true)
  const risk: Record<string, number> = {}
  for (const f of forecast) risk[String(f.corridor_id)] = f.lambda_upper
  return {
    risk,
    placement: opt.placement,
    coverage_pct: opt.coverage_pct,
    exp_resp_min: opt.exp_resp_min ?? PRAHARI_BASELINE.exp_resp_min,
    diversions: getDivert(10),
    briefing: getBriefing(date, shift),
  }
}

export function getFramesMeta() {
  return {
    demo_dates: ['2024-03-04', '2024-03-05', '2024-03-06', '2024-03-07', '2024-03-08', '2024-03-09'],
    shifts: [0, 1, 2],
    p_values: [4, 6, 8, 10, 12, 18],
    default_p: DEFAULT_P,
    tau_min: DEFAULT_TAU,
  }
}

export function getKpis(date: string, shift: ShiftId, p = DEFAULT_P): KpiSnapshot {
  const frame = getFrame(date, shift, p)
  return {
    coverage_pct: frame.coverage_pct,
    coverage_delta: frame.coverage_pct - BAU_BASELINE.coverage_pct,
    exp_resp_min: frame.exp_resp_min,
    resp_delta: BAU_BASELINE.exp_resp_min - frame.exp_resp_min,
    units: p,
    open_incidents: getIncidents(date, shift).filter((i) => !i.acked).length,
  }
}

export function getActions(date: string, shift: ShiftId, p = DEFAULT_P): ActionRecommendation[] {
  const forecast = getForecast(date, shift)
  const opt = getOptimize(date, shift, p, DEFAULT_TAU, true)
  return forecast.slice(0, 4).map((f, i) => {
    const confidence = Number((0.92 - i * 0.04).toFixed(2))
    return {
      id: `action-${f.corridor_id}`,
      rank: i + 1,
      title: i === 0 ? `Deploy ${opt.placement[String(f.corridor_id)] ?? 2} officers` : i === 1 ? 'Pre-position units' : 'Watch corridor',
      corridor_id: f.corridor_id,
      corridor_name: CORRIDORS[f.corridor_id].name,
      units: opt.placement[String(f.corridor_id)] ?? (i === 0 ? 2 : 1),
      why: WHY_DRIVERS.slice(0, 3 + (i % 2)),
      confidence,
      abstain: confidence < 0.75,
      type: i === 0 ? 'deploy' : i === 1 ? 'preposition' : 'watch',
    }
  })
}

export function getActionsResponse(date: string, shift: ShiftId, p = DEFAULT_P): ActionsResponse {
  return {
    actions: getActions(date, shift, p),
    date,
    shift: shift - 1,
    p,
    basis: 'LEARNED+PRESCRIBED',
    proposal: true,
  }
}

export function getCloseCorridor(
  date: string,
  shift: ShiftId,
  closedCorridor: number,
  p = DEFAULT_P,
  tau = DEFAULT_TAU,
  robust = true,
): CloseCorridorRes {
  const baseline = getOptimize(date, shift, p, tau, robust)
  const closed = getOptimize(date, shift, p, tau, robust)
  const penalty = 6 + (closedCorridor % 3) * 2
  const coverage = Math.max(40, baseline.coverage_pct - penalty)
  const resp = (baseline.exp_resp_min ?? 8) + penalty * 0.15
  return {
    closed_corridor: closedCorridor,
    placement: closed.placement,
    coverage_pct: Number(coverage.toFixed(1)),
    exp_resp_min: Number(resp.toFixed(1)),
    baseline_coverage_pct: baseline.coverage_pct,
    baseline_exp_resp_min: baseline.exp_resp_min ?? PRAHARI_BASELINE.exp_resp_min,
    coverage_delta: Number((coverage - baseline.coverage_pct).toFixed(1)),
    resp_delta: Number((resp - (baseline.exp_resp_min ?? 8)).toFixed(1)),
    diversion: getDivert(closedCorridor),
    basis: 'LEARNED+PRESCRIBED',
    proposal: true,
  }
}

export function getHotspots(date: string, shift: ShiftId, k = 10) {
  const hotspots = getForecast(date, shift).slice(0, k).map((f, i) => ({
    rank: i + 1,
    corridor_id: f.corridor_id,
    corridor_name: CORRIDORS[f.corridor_id]?.name ?? '',
    lambda_upper: f.lambda_upper,
  }))
  return {
    hotspots,
    date,
    shift: shift - 1,
    k,
  }
}

export function getValidation(): ValidationPack {
  return {
    forecast_vs_baselines: [
      { method: 'model', poisson_dev: MODEL_METRICS.poisson_dev, precision_at_5: MODEL_METRICS.precision_at_k },
      { method: 'seasonal_naive', poisson_dev: MODEL_METRICS.baselines.seasonal_naive, precision_at_5: 0.588 },
      { method: 'hist_mean', poisson_dev: MODEL_METRICS.baselines.hist_mean, precision_at_5: 0.619 },
      { method: 'uniform', poisson_dev: MODEL_METRICS.baselines.uniform, precision_at_5: 0.376 },
    ],
    forecast_calibration: [
      { pred: 0.28, obs: 0.18, n: 958 },
      { pred: 0.59, obs: 0.35, n: 958 },
      { pred: 0.96, obs: 1.09, n: 958 },
      { pred: 1.39, obs: 1.58, n: 957 },
    ],
    allocation_pareto: [
      { method: 'optimized', coverage_pct: PRAHARI_BASELINE.coverage_pct, exp_resp_min: PRAHARI_BASELINE.exp_resp_min },
      { method: 'mclp', coverage_pct: 92.09, exp_resp_min: 6.63 },
      { method: 'volume', coverage_pct: 74.2, exp_resp_min: 8.6 },
      { method: 'random', coverage_pct: 65.7, exp_resp_min: 10.0 },
      { method: 'no_action', coverage_pct: BAU_BASELINE.coverage_pct, exp_resp_min: BAU_BASELINE.exp_resp_min },
    ],
    face_validity_hits: [
      { rank: 1, corridor_id: 10, name: 'Mysore Road', mean_lambda_upper: 3.97, name_matches_chokepoint: false, hosts_known_chokepoint: null },
      { rank: 2, corridor_id: 18, name: 'Tumkur Road', mean_lambda_upper: 3.78, name_matches_chokepoint: false, hosts_known_chokepoint: null },
      { rank: 3, corridor_id: 2, name: 'Bellary Road 1', mean_lambda_upper: 3.53, name_matches_chokepoint: false, hosts_known_chokepoint: 'Hebbal' },
    ],
    allocation_gini: [{ method: 'optimized', gini: 0.24 }],
    ablation_table: [{ feature: 'hour_of_day', delta_poisson_dev: 0.04 }],
    metrics: {
      ...MODEL_METRICS,
      picp_0_90: MODEL_METRICS.picp,
      walk_forward: {
        poisson_dev: MODEL_METRICS.poisson_dev,
        precision_at_k: MODEL_METRICS.precision_at_k,
        pai: MODEL_METRICS.pai,
      },
      n_corridors: 21,
    },
    statement: 'predicts roads/junctions/corridors, never persons',
    basis: 'LEARNED forecast + PRESCRIBED optimization validation pack',
  }
}

export function getCorridorDetail(corridorId: number, date: string, shift: ShiftId): CorridorDetail | null {
  const corridor = CORRIDORS.find((c) => c.id === corridorId)
  if (!corridor) return null
  const forecast = getForecast(date, shift)
  const row = forecast.find((f) => f.corridor_id === corridorId) ?? null
  const opt = getOptimize(date, shift, DEFAULT_P, DEFAULT_TAU, true)
  return {
    corridor,
    forecast: row,
    band: forecastBandData(corridorId),
    placement: opt.placement[String(corridorId)] ?? 0,
    sop_text: `Standard operating procedure for ${corridor.name}: pre-position PCR at peak nodes, maintain diversion readiness on adjacent ORR segments. Escalate to ACP if λ upper exceeds 5.0 for two consecutive shifts.`,
    incidents_24h: Math.max(1, Math.round((row?.lambda_upper ?? 2) * 1.8)),
  }
}

export function getIntegrationStatus(): IntegrationStatus {
  return {
    integrations: [
      { name: 'ASTraM', status: 'connected', mode: 'replay', last_sync: new Date().toISOString() },
      { name: 'Mappls', status: 'degraded', mode: 'fixture', last_sync: new Date().toISOString() },
      { name: 'BTIS VMS', status: 'offline', mode: 'fixture' },
      { name: 'Keycloak', status: 'offline', mode: 'fixture' },
    ],
  }
}

export function getSimulate(magnitude = 1): SimRes {
  const boost = magnitude * 0.08
  return {
    coverage_pct: Number((PRAHARI_BASELINE.coverage_pct - magnitude * 2).toFixed(1)),
    exp_resp_min: Number((PRAHARI_BASELINE.exp_resp_min + magnitude * 0.4).toFixed(1)),
    vs_baselines: {
      coverage_pct: PRAHARI_BASELINE.coverage_pct - BAU_BASELINE.coverage_pct + boost * 10,
      exp_resp_min: BAU_BASELINE.exp_resp_min - PRAHARI_BASELINE.exp_resp_min,
    },
  } as SimRes
}

export function sparklineData(corridorId: number): number[] {
  const base = RISK_SEED[corridorId] ?? 2
  return Array.from({ length: 24 }, (_, i) => base + Math.sin(i / 3) * 0.8 + (i > 14 && i < 20 ? 1.2 : 0))
}

export function forecastBandData(corridorId: number): { hour: string; point: number; upper: number; lower: number }[] {
  const base = RISK_SEED[corridorId] ?? 2
  return Array.from({ length: 16 }, (_, i) => {
    const h = 6 + i
    const point = base + (i > 8 && i < 14 ? 1.5 : 0) + Math.sin(i / 4) * 0.3
    return {
      hour: `${String(h).padStart(2, '0')}:00`,
      point: Number(point.toFixed(2)),
      upper: Number((point * 1.35).toFixed(2)),
      lower: Number((point * 0.65).toFixed(2)),
    }
  })
}

export const DEFAULT_CONTEXT = { date: DEFAULT_DATE, shift: DEFAULT_SHIFT as ShiftId }

export function getFramesBundle(date: string) {
  const meta = getFramesMeta()
  const shifts: Record<string, { default_p: number; p: Record<string, ReturnType<typeof getFrame>> }> = {}
  for (const s of [1, 2, 3] as ShiftId[]) {
    const key = String(s - 1)
    shifts[key] = { default_p: DEFAULT_P, p: {} }
    for (const p of [4, 6, 8, 10, 12, 18]) {
      shifts[key].p[String(p)] = getFrame(date, s, p)
    }
  }
  return { date, meta, shifts }
}

export function getInject(date: string, shift: ShiftId, corridor: number, magnitude: number, p: number) {
  const base = getOptimize(date, shift, p, DEFAULT_TAU, true)
  const risk: Record<string, number> = {}
  for (const c of CORRIDORS) risk[String(c.id)] = lambdaFor(c.id, shift, date).upper
  risk[String(corridor)] = magnitude * 2
  return {
    risk,
    placement: base.placement,
    coverage_pct: Math.max(70, base.coverage_pct - magnitude * 2),
    exp_resp_min: (base.exp_resp_min ?? 8) + magnitude * 0.3,
    diversions: null,
    injected_corridor: corridor,
    spike_to: magnitude * 2,
    date,
    shift: shift - 1,
    proposal: true,
  }
}

export function getSimulateRes(date: string, shift: ShiftId, placement: Record<string, number>) {
  const total = Object.values(placement).reduce((s, v) => s + v, 0)
  return {
    coverage: Math.min(98, 45 + total * 2.5),
    exp_resp: Math.max(5, 14 - total * 0.35),
    vs_baselines: {
      no_action: { coverage: BAU_BASELINE.coverage_pct, exp_resp: BAU_BASELINE.exp_resp_min },
      optimized: { coverage: PRAHARI_BASELINE.coverage_pct, exp_resp: PRAHARI_BASELINE.exp_resp_min },
    },
    date,
    shift: shift - 1,
    proposal: true,
  }
}

export function getChatReply(prompt: string) {
  return {
    text: `Template response for: "${prompt.slice(0, 80)}". Deploy per MCLP optimizer; coverage target ~92%. (Proposal — requires human approval.)`,
    tool_runs: ['forecast_tool', 'optimize_tool'],
    sources: [{ type: 'forecast', date: DEFAULT_DATE }],
    mode: 'template' as const,
  }
}

export function getModelCard() {
  return {
    metrics: MODEL_METRICS,
    statement: 'predicts roads/junctions/corridors, never persons',
    basis: 'predict-then-optimize (LEARNED forecast + PRESCRIBED optimization)',
    notes: { forecast: 'LEARNED', placement: 'PRESCRIBED' },
  }
}

export function getAudit(limit: number) {
  return {
    entries: [
      { seq: 1, ts: new Date().toISOString(), action: 'deployment.publish', payload: { note: 'demo' }, hash: 'a3f8c21', prev_hash: '0000' },
    ].slice(0, limit),
    integrity: true,
    count: 1,
  }
}

export function getIntegrations() {
  const now = new Date().toISOString()
  return {
    integrations: [
      { id: 'astram', name: 'ASTraM', status: 'connected', last_sync: now, description: 'BTP incident feed + 15-min officer push', mode: 'replay' },
      { id: 'mappls', name: 'Mappls', status: 'connected', last_sync: now, description: 'Basemap, routing, distance matrix', mode: 'fixture' },
      { id: 'hoysala', name: 'Hoysala AVL', status: 'connected', last_sync: now, description: 'Patrol GPS positions (mock)', mode: 'replay' },
      { id: 'whatsapp', name: 'WhatsApp', status: 'connected', last_sync: now, description: 'Station group alerts', mode: 'replay' },
    ],
    last_sync: now,
    push_queue: { pending: 0, total: 0, last_flush: now },
  }
}

export function getHoysalaUnits() {
  const now = new Date().toISOString()
  return {
    units: [
      { unit_id: 'HOY-021', corridor_id: 4, lat: 12.9716, lon: 77.5946, status: 'available' },
      { unit_id: 'HOY-018', corridor_id: 7, lat: 12.9352, lon: 77.6245, status: 'en_route' },
      { unit_id: 'HOY-033', corridor_id: 11, lat: 12.989, lon: 77.641, status: 'available' },
    ],
    source: 'mock-gps',
    last_sync: now,
  }
}

export function getActionsFixture(date: string, shift: ShiftId) {
  const forecast = getForecast(date, shift)
  return {
    actions: forecast.slice(0, 4).map((f, i) => ({
      id: `action-${f.corridor_id}`,
      rank: i + 1,
      title: i === 0 ? 'Deploy officers — surge watch' : 'Watch corridor',
      corridor_id: f.corridor_id,
      corridor_name: CORRIDORS[f.corridor_id].name,
      units: i === 0 ? 2 : 1,
      why: WHY_DRIVERS.slice(0, 2),
      confidence: Number((0.92 - i * 0.04).toFixed(2)),
      type: i === 0 ? 'deploy' : 'watch',
    })),
    date,
    shift,
    source: 'fixtures',
  }
}

export function getValidationFixture() {
  return {
    dpdp_statement: 'Corridor-level forecasts only — no person-level data (DPDP compliant).',
    intended_use: 'Pre-position traffic personnel on road corridors before incident clusters.',
    prohibited_use: ['Person-level risk scoring', 'Predictive policing', 'Automated signal actuation without approval'],
    bias_guardrail: {
      status: 'active',
      checks: ['No demographic features', 'Corridor-only risk surface', 'Fairness monitor on coverage Gini'],
      last_review: '2026-06-01',
      reviewer: 'BTP AI governance cell',
    },
    grounding_policy: 'AI outputs must cite artifact-backed numbers or SOP chunks.',
  }
}

export function getDriftFixture() {
  return {
    data_drift_score: 0.14,
    prediction_drift_score: 0.09,
    threshold: 0.25,
    status: 'healthy',
    last_retrain: '2026-05-15',
    last_check: new Date().toISOString(),
    features: [
      { name: 'hour_of_day', psi: 0.08, status: 'ok' },
      { name: 'corridor_lambda', psi: 0.14, status: 'ok' },
    ],
    notes: { concept_drift: 'Not measurable without live labels' },
  }
}

export function getRagFixture(query: string) {
  return {
    answer: `Fixture SOP answer for: "${query.slice(0, 60)}". Deploy advance-warning zone per IRC SP:55.`,
    citations: [{ source: 'BTP Diversion Playbook', section: '§1 unplanned closure' }],
    confidence: 0.85,
    grounded: true,
    mode: 'fixture',
  }
}

export function getVoiceStatusFixture() {
  return {
    enabled: true,
    ready: true,
    stt_model: 'saaras:v3',
    tts_model: 'bulbul:v3',
    languages: ['en-IN', 'kn-IN', 'hi-IN', 'ta-IN', 'te-IN'],
  }
}

export function getVoiceConfirmFixture(decision: 'confirm' | 'cancel') {
  if (decision === 'cancel') {
    return {
      commands: [],
      speak_text: 'Cancelled.',
      cleared: true,
    }
  }
  return {
    commands: [{ type: 'approve_action', action_id: 'action-4', confirmed: true }],
    speak_text: 'Confirmed.',
    cleared: true,
  }
}

export function getVoiceSttFixture() {
  return {
    transcript: 'Mysore Road — two officers needed near Nayandahalli junction',
    confidence: 0.91,
    language: 'en-IN',
    mode: 'fixture',
    request_id: null,
  }
}

export function getVoiceTtsFixture() {
  return {
    audio_b64: btoa('PRAHARI_VOICE_FIXTURE'),
    text: 'Assignment: Mysore Road. Pre-position two officers.',
    language: 'en-IN',
    speaker: 'shubh',
    audio_mime: 'audio/wav',
    mode: 'fixture',
    request_id: null,
  }
}

type VoiceTurnFixtureBody = {
  session_id?: string
  messages?: { role: string; content: string }[]
  ui_snapshot?: { shift?: number }
}

/** Rule-based offline voice turn — maps common utterances to executable VoiceCommand[]. */
export function getVoiceTurnFixture(body: VoiceTurnFixtureBody = {}) {
  const sessionId =
    typeof body.session_id === 'string' && body.session_id.length > 0
      ? body.session_id
      : `fixture-${Date.now()}`

  const lastUser = [...(body.messages ?? [])].reverse().find((m) => m.role === 'user')?.content ?? ''
  const text = lastUser.trim().toLowerCase()
  const dataAsOf = new Date().toISOString()

  type Rule = { match: (t: string) => boolean; intent: string; speak: string; commands: Record<string, unknown>[] }
  const rules: Rule[] = [
    {
      match: (t) => /open incidents|go to incidents|show incidents/.test(t),
      intent: 'navigate',
      speak: 'Opening incidents.',
      commands: [{ type: 'navigate', path: '/incidents' }],
    },
    {
      match: (t) => /open forecast|go to forecast|show forecast/.test(t),
      intent: 'navigate',
      speak: 'Opening forecast.',
      commands: [{ type: 'navigate', path: '/forecast' }],
    },
    {
      match: (t) => /open diversions|go to diversions/.test(t),
      intent: 'navigate',
      speak: 'Opening diversions.',
      commands: [{ type: 'navigate', path: '/diversions' }],
    },
    {
      match: (t) => /show risk|toggle risk|turn on risk|risk layer/.test(t),
      intent: 'ui_control',
      speak: 'Risk layer toggled.',
      commands: [{ type: 'set_layer', layer: 'risk', visible: true }],
    },
    {
      match: (t) => /show units|toggle units|units layer/.test(t),
      intent: 'ui_control',
      speak: 'Units layer toggled.',
      commands: [{ type: 'set_layer', layer: 'units', visible: true }],
    },
    {
      match: (t) => /pause|stop replay|hold/.test(t),
      intent: 'ui_control',
      speak: 'Replay paused.',
      commands: [{ type: 'set_playing', playing: false }],
    },
    {
      match: (t) => /play|resume|start replay/.test(t),
      intent: 'ui_control',
      speak: 'Replay playing.',
      commands: [{ type: 'set_playing', playing: true }],
    },
    {
      match: (t) => /shift (?:two|2|s2|second)|evening shift/.test(t),
      intent: 'ui_control',
      speak: 'Shift set to S2.',
      commands: [{ type: 'set_shift', shift: 2 }],
    },
    {
      match: (t) => /shift (?:three|3|s3|night)|night shift/.test(t),
      intent: 'ui_control',
      speak: 'Shift set to S3.',
      commands: [{ type: 'set_shift', shift: 3 }],
    },
    {
      match: (t) => /shift (?:one|1|s1|morning)|morning shift/.test(t),
      intent: 'ui_control',
      speak: 'Shift set to S1.',
      commands: [{ type: 'set_shift', shift: 1 }],
    },
    {
      match: (t) =>
        /what(?:'s| is) (?:the )?(?:situation|status|happening)|brief me|read me/.test(t),
      intent: 'read',
      speak: 'Top risk corridors are CBD 1, Mysore Road, and Hosur Road for this shift.',
      commands: [],
    },
    {
      match: (t) => /close corridor|close mysore|close cbd/.test(t),
      intent: 'mutate',
      speak: 'Close corridor Mysore Road — confirm?',
      commands: [
        {
          type: 'confirm_required',
          pending: { type: 'close_corridor', corridor_id: 10 },
          prompt: 'Close Mysore Road corridor?',
        },
      ],
    },
  ]

  const hit = rules.find((r) => r.match(text))
  const transcript =
    lastUser ||
    (hit?.intent === 'read'
      ? "What's the situation?"
      : hit?.commands[0]?.type === 'navigate'
        ? 'Open incidents'
        : 'Show risk layer')

  return {
    transcript,
    intent: hit?.intent ?? 'clarify',
    speak_text:
      hit?.speak ??
      "I didn't catch that. Try 'what's the situation', 'open incidents', or 'show risk layer'.",
    commands: hit?.commands ?? [],
    sources: [],
    session_id: sessionId,
    mode: 'fixture',
    grounded: true,
    data_as_of: dataAsOf,
  }
}

export function getBriefingApprove(body: { date?: string; shift?: number; id?: string }) {
  const date = body.date ?? DEFAULT_DATE
  const shift = body.shift ?? DEFAULT_SHIFT - 1
  const id = body.id ?? `briefing-${date}-s${shift + 1}`
  return {
    ok: true,
    id,
    status: 'approved',
    published_at: new Date().toISOString(),
  }
}

export function getDeploymentPublish(body: {
  date?: string
  shift?: ShiftId
  placement?: Record<string, number>
  p?: number
  note?: string
}) {
  const date = body.date ?? DEFAULT_DATE
  const shift = (body.shift ?? DEFAULT_SHIFT) as ShiftId
  if (!body.placement || Object.keys(body.placement).length === 0) {
    getOptimize(date, shift, body.p ?? DEFAULT_P, DEFAULT_TAU, true)
  }
  return { id: `dep-${Date.now()}`, status: 'published' }
}

function attendancePct(corridorId: number, shiftInternal: number) {
  const raw = (corridorId * 17 + shiftInternal * 31 + 73) % 11
  return Math.round((85 + raw) * 10) / 10
}

export function getShiftPlan(date: string) {
  const shiftHours: Record<number, string> = {
    0: '07:00–14:00',
    1: '14:00–22:00',
    2: '22:00–06:00',
  }
  const shifts = ([0, 1] as number[]).map((shiftInternal) => {
    const shiftId = (shiftInternal + 1) as ShiftId
    const opt = getOptimize(date, shiftId, DEFAULT_P, DEFAULT_TAU, true)
    const prevShiftId = (shiftInternal === 0 ? 3 : shiftInternal) as ShiftId
    const prevOpt = getOptimize(date, prevShiftId, DEFAULT_P, DEFAULT_TAU, true)
    const staffing = getStaffing(date, shiftId).slice(0, 12)

    const rows = staffing.map((row) => {
      const planned = opt.placement[String(row.corridor_id)] ?? 0
      const current = prevOpt.placement[String(row.corridor_id)] ?? planned
      const att = attendancePct(row.corridor_id, shiftInternal)
      const rostered = Math.max(planned, row.officers, 1)
      const present = Math.max(0, Math.round(rostered * att / 100))
      return {
        corridor_id: row.corridor_id,
        corridor_name: CORRIDORS[row.corridor_id]?.name ?? `C${row.corridor_id}`,
        current_units: current,
        planned_units: planned,
        planned,
        current,
        delta: planned - current,
        attendance_gap: present < rostered && planned > current,
        attendance_pct: att,
      }
    })

    const relocations = rows.filter((r) => r.delta !== 0).length

    return {
      shift: shiftInternal,
      label: shiftInternal === 0 ? 'S1' : 'S2',
      hours: shiftHours[shiftInternal] ?? 'shift',
      rows,
      placement: opt.placement,
      coverage_pct: opt.coverage_pct,
      exp_resp_min: opt.exp_resp_min,
      relocations: Math.min(relocations, 3),
      max_relocations: 3,
      attendance_gaps: rows.filter((r) => r.attendance_gap).length,
      approved: false,
      published: false,
    }
  })

  return { date, shifts, proposal: true }
}

export function getBandobast(body: {
  event_type: string
  corridor_id: number
  expected_crowd: number
  date: string
  shift: ShiftId
  venue?: string
}) {
  const corridor = CORRIDORS[body.corridor_id]
  const venueName = body.venue ?? corridor?.name ?? 'venue'
  const officers = Math.max(50, Math.ceil(body.expected_crowd / 500))
  const divert = getDivert(body.corridor_id)
  const shiftInternal = body.shift - 1
  const opt = getOptimize(body.date, body.shift, DEFAULT_P, DEFAULT_TAU, true)
  const stagingUnits = opt.placement[String(body.corridor_id)] ?? 4

  const orderText = `BANDOBAST ORDER — ${body.date} · Shift S${body.shift}
Event: ${body.event_type} at ${venueName}
Expected crowd: ${body.expected_crowd.toLocaleString()}

MANPOWER
• ${officers} officers required
• Staging on venue: ${stagingUnits}
• Perimeter: ${Math.max(12, Math.floor(officers / 4))} · Traffic control: ${Math.max(8, Math.floor(officers / 6))}

BARRICADE (IRC SP:55)
• Zones: advance_warning, taper, buffer, work, termination

DIVERSION
• Primary: ${divert.primary.map((id) => CORRIDORS[id]?.name).join(' → ')}
• Alternate: ${divert.alt.map((id) => CORRIDORS[id]?.name).join(', ')}

STAGING
• Medical: north gate triage + 2 ambulances on standby
• Exit: staggered dispersal via ${CORRIDORS[(body.corridor_id + 2) % 21].name}

(Proposal — requires ACP/DCP approval.)`

  return {
    event_type: body.event_type,
    venue_corridor: body.corridor_id,
    venue_name: venueName,
    expected_crowd: body.expected_crowd,
    date: body.date,
    shift: shiftInternal,
    officers_needed: officers,
    manpower: {
      total_officers: officers,
      staging_on_venue: stagingUnits,
      perimeter: Math.max(12, Math.floor(officers / 4)),
      traffic_control: Math.max(8, Math.floor(officers / 6)),
      reserve: Math.max(6, Math.floor(officers / 8)),
    },
    barricade: divert.barricade as Record<string, unknown>,
    diversion: {
      primary: divert.primary,
      alt: divert.alt,
      preempt: divert.preempt,
      barricade: divert.barricade as Record<string, unknown>,
      source: divert.source,
    },
    staging_placement: opt.placement,
    coverage_pct: opt.coverage_pct,
    exp_resp_min: opt.exp_resp_min,
    spike_to: 6.5,
    medical_notes: `Stage one ambulance at ${venueName}; designate casualty collection point 200 m from main crowd line.`,
    exit_notes: `Stagger dispersal via ${CORRIDORS[(body.corridor_id + 2) % 21].name}; hold alternate for overflow.`,
    proposal: true,
    basis: 'LEARNED+PRESCRIBED',
    order_text: orderText,
  }
}

export function getAdvisory(body: { closed_corridor?: number; order_text?: string; date?: string; shift?: ShiftId }) {
  const date = body.date ?? DEFAULT_DATE
  const shift = body.shift ?? DEFAULT_SHIFT
  const closed = body.closed_corridor ?? 10
  const corridor = CORRIDORS[closed]
  const divert = getDivert(closed)
  const cname = corridor?.name ?? 'Corridor'
  const altNames = divert.alt.map((id) => CORRIDORS[id]?.name ?? `C${id}`)
  const primaryNames = divert.primary.map((id) => CORRIDORS[id]?.name ?? `C${id}`)

  const text = body.order_text
    ? `PUBLIC ADVISORY — ${date}\n\n${body.order_text.slice(0, 400)}…\n\nShare via @blrcitytraffic`
    : `TRAFFIC ADVISORY — Bengaluru Traffic Police\n\n${cname} (Corridor ${closed}) is temporarily affected. Motorists are advised to use alternate routes. Primary detour via ${primaryNames.join(' → ')}. Alternate route: ${altNames.join(' → ')}. Effective immediately through end of shift. Parking restrictions apply near the closure zone.`

  return {
    closed_corridor: closed,
    corridor_name: cname,
    title: `Traffic Advisory: ${cname} closure / diversion`,
    text,
    closures: [`${cname} (Corridor ${closed}) — partial closure with staged barricades per IRC SP:55`],
    timings: `Shift S${shift} · effective through end of shift`,
    alternates: [
      `Primary: ${primaryNames.join(' → ')}`,
      ...(altNames.length ? [`Alternate: ${altNames.join(' → ')}`] : []),
    ],
    parking: `Avoid parking within 500 m of ${cname}. Use peripheral lots on ${altNames[0] ?? 'adjacent ORR segments'}.`,
    language: 'en',
    proposal: true,
    social_ready: true,
    channels: ['X/Twitter', 'WhatsApp broadcast', 'Namma Bengaluru'],
    hashtags: ['#BTPAdvisory', '#BengaluruTraffic'],
    mode: 'template' as const,
    basis: 'PRESCRIBED (diversion plan)',
  }
}

export function getAnomalies(date: string, shift: ShiftId) {
  const forecast = getForecast(date, shift)
  const median = forecast.length
    ? forecast.reduce((s, f) => s + f.lambda_upper, 0) / forecast.length
    : 2.5
  const threshold = median * 2

  const anomalies = forecast
    .filter((f) => f.lambda_upper > threshold)
    .slice(0, 6)
    .map((f) => {
      const ratio = median > 0 ? f.lambda_upper / median : f.lambda_upper
      const severity = ratio >= 4 ? 'critical' as const : ratio >= 2.5 ? 'warning' as const : 'watch' as const
      const deltaPct = Number(((ratio - 1) * 100).toFixed(0))
      return {
        corridor_id: f.corridor_id,
        corridor_name: CORRIDORS[f.corridor_id]?.name ?? `C${f.corridor_id}`,
        lambda_upper: f.lambda_upper,
        median: Number(median.toFixed(4)),
        ratio: Number(ratio.toFixed(3)),
        severity,
        id: `anom-${date}-${shift}-${f.corridor_id}`,
        tier: severity,
        delta_pct: deltaPct,
      }
    })

  return { anomalies, date, shift: shift - 1, median_lambda_upper: Number(median.toFixed(4)) }
}

export function getDraftOrder(body: {
  context_type: string
  payload: Record<string, unknown>
  date?: string
  shift?: number
}) {
  const payload = body.payload
  const venue = String(payload.venue_name ?? payload.venue ?? 'venue')
  const crowd = Number(payload.expected_crowd ?? 25000)
  const eventType = String(payload.event_type ?? 'event')
  const date = String(body.date ?? payload.date ?? DEFAULT_DATE)
  const orderText = `BANDOBAST ORDER — ${date}
Event: ${eventType} at ${venue}
Expected crowd: ${crowd.toLocaleString()}

MANPOWER & STAGING per optimizer JSON.
(Proposal — requires ACP/DCP approval.)`

  return {
    order_text: orderText,
    title: `Draft order — ${eventType}`,
    language: 'en',
    proposal: true,
    basis: 'template+optimizer',
  }
}

export function getSurge(date: string, shift: ShiftId) {
  return {
    warnings: [
      {
        id: 'surge-rcb-2025',
        event_name: 'RCB match-end dispersal',
        venue_corridor: 11,
        venue_name: CORRIDORS[11].name,
        event_date: date,
        expected_crowd: 280000,
        risk_score: 0.91,
        tier: 'critical' as const,
        signals: [
          { source: 'Metro ridership', value: 966000, baseline: 600000, delta_pct: 61, unit: 'trips' },
          { source: 'Social buzz', value: 17_000_000, baseline: 2_000_000, delta_pct: 750, unit: 'views' },
          { source: 'Forecast λ upper', value: 6.8, baseline: 3.2, delta_pct: 112, unit: 'incidents/h' },
        ],
        recommendation: 'Pre-position 40+ officers on ORR East egress; activate bandobast playbook 48h ahead.',
      },
      {
        id: 'surge-festival-1',
        event_name: 'Weekend festival ingress',
        venue_corridor: 4,
        venue_name: CORRIDORS[4].name,
        event_date: date,
        expected_crowd: 45000,
        risk_score: 0.62,
        tier: 'warning' as const,
        signals: [
          { source: 'Ticketing proxy', value: 42000, baseline: 15000, delta_pct: 180, unit: 'tickets' },
          { source: 'Forecast λ upper', value: 4.1, baseline: 2.8, delta_pct: 46, unit: 'incidents/h' },
        ],
        recommendation: 'Watch CBD corridors; stage 2 PCR at venue ring by 16:00.',
      },
    ],
    date,
    shift: shift - 1,
    mode: 'event-metadata',
    proposal: true,
  }
}

export function getGreenCorridorPlan(body: {
  origin_corridor: number
  dest_corridor: number
  priority: 'vip' | 'ambulance' | 'both'
}) {
  const originName = CORRIDORS[body.origin_corridor]?.name ?? `Corridor ${body.origin_corridor}`
  const destName = CORRIDORS[body.dest_corridor]?.name ?? `Corridor ${body.dest_corridor}`
  const priority = body.priority === 'vip' ? 'vip' : 'ambulance'
  const conflict = body.priority === 'both' || (priority === 'ambulance' && body.origin_corridor % 3 === 0)
  return {
    route: [originName, `ORR segment ${(body.origin_corridor % 5) + 1}`, destName],
    eta_min: conflict ? 14 : 11,
    junctions: ['J-412', 'J-418', 'J-421'],
    conflict,
    resolution: conflict
      ? 'Ambulance priority per BTP SOP; VIP held 3 min then ORR North detour'
      : null,
    priority,
    proposal: true,
  }
}

export function getTriage(body: { text?: string; source?: string; incident_id?: string; description?: string }) {
  const incident_id = body.incident_id ?? body.source ?? `inc-${Date.now()}`
  const text = body.description ?? body.text ?? incident_id
  const lower = text.toLowerCase()
  let category = 'Unplanned micro-event'
  let priority: 'watch' | 'warning' | 'critical' = 'watch'
  let route_to = 'Sector officer'
  let actions = ['Acknowledge', 'Field verify', 'Monitor 30 min']

  if (/ambulance|medical|injur/.test(lower)) {
    category = 'Medical emergency'
    priority = 'critical'
    route_to = 'DCP Control Room'
    actions = ['Dispatch ambulance escort', 'Open green corridor', 'Notify nearest hospital']
  } else if (/accident|collision/.test(lower)) {
    category = 'Road accident'
    priority = 'warning'
    route_to = 'ACP Traffic North'
    actions = ['Deploy PCR', 'Set advance-warning zone', 'Check diversion readiness']
  } else if (/protest|rally|crowd/.test(lower)) {
    category = 'Crowd / protest'
    priority = 'warning'
    route_to = 'ACP Law & Order'
    actions = ['Stage barricade team', 'Monitor choke points', 'Brief sector officer']
  } else if (/breakdown|waterlog|signal/.test(lower)) {
    category = 'Traffic congestion / breakdown'
    priority = 'watch'
    route_to = 'ACP Traffic North'
    actions = ['Acknowledge', 'Pre-position PCR', 'Monitor 30 min']
  }

  return {
    incident_id,
    category,
    priority,
    route_to,
    summary: `Classified inbound report — ${category.toLowerCase()} (${priority}).`,
    suggested_actions: actions,
    confidence: 0.86,
    mode: 'rules',
    proposal: true,
  }
}

export function getClearance(corridorId: number, causeGroup?: string | null) {
  const globalMin = 52
  const grp = causeGroup?.toLowerCase() ?? 'others'
  const groupAdj =
    grp === 'breakdown' ? 1.1 : grp === 'accident' ? 1.25 : grp === 'waterlogging' ? 1.15 : 1.0
  const corridorAdj = 1.0 + 0.04 * (corridorId % 5) - 0.02 * (corridorId % 3)
  const minutes = Math.round(Math.min(180, Math.max(15, globalMin * groupAdj * corridorAdj)) * 10) / 10

  return {
    corridor_id: corridorId,
    corridor_name: CORRIDORS[corridorId]?.name ?? null,
    predicted_clearance_min: minutes,
    cause_group: causeGroup ?? null,
    basis: 'LEARNED+PRESCRIBED',
    proposal: true,
  }
}

export function getVisionVerify() {
  return {
    verified: true,
    description: 'Two-wheeler wrong-way movement detected near barricade taper zone.',
    violations: ['wrong_way', 'no_helmet'],
    confidence: 0.78,
    mode: 'fixture',
  }
}

let alertSettingsStore = {
  thresholds: { watch_ratio: 2.0, warning_ratio: 2.5, critical_ratio: 4.0 },
  ack_fatigue_min: 10,
  channels: ['sse', 'toast', 'whatsapp'],
  updated_at: new Date().toISOString(),
}

export function getAlertSettings() {
  return { ...alertSettingsStore }
}

export function putAlertSettings(body: typeof alertSettingsStore) {
  alertSettingsStore = {
    ...body,
    updated_at: new Date().toISOString(),
  }
  return getAlertSettings()
}

/* ─── Theme 2: incident severity / clearance / post-event / calibration ─── */

const SEVERITY_SEED: { cid: number; idx: number; n: number; elev: number; crit: number }[] = [
  { cid: 10, idx: 0.81, n: 142, elev: 0.39, crit: 0.18 },
  { cid: 4, idx: 0.74, n: 121, elev: 0.34, crit: 0.14 },
  { cid: 7, idx: 0.69, n: 98, elev: 0.31, crit: 0.11 },
  { cid: 11, idx: 0.63, n: 87, elev: 0.28, crit: 0.09 },
  { cid: 18, idx: 0.58, n: 76, elev: 0.25, crit: 0.07 },
  { cid: 2, idx: 0.52, n: 64, elev: 0.22, crit: 0.06 },
  { cid: 16, idx: 0.47, n: 55, elev: 0.19, crit: 0.05 },
  { cid: 1, idx: 0.41, n: 48, elev: 0.16, crit: 0.04 },
  { cid: 19, idx: 0.36, n: 39, elev: 0.13, crit: 0.03 },
  { cid: 8, idx: 0.29, n: 31, elev: 0.10, crit: 0.02 },
]

export function getSeverity(): Severity[] {
  return SEVERITY_SEED.map((s) => ({
    corridor_id: s.cid,
    severity_index: s.idx,
    n_events: s.n,
    share_elevated: s.elev,
    share_critical: s.crit,
  }))
}

const SEVERITY_DRIVERS = [
  ['requires_road_closure', 'veh_type=truck', 'peak_hour'],
  ['cause=accident', 'lane_blockage', 'rain'],
  ['cause=breakdown', 'off_peak', 'single_vehicle'],
  ['waterlogging', 'low_visibility', 'arterial'],
  ['public_event', 'crowd_egress', 'evening_peak'],
]

export function getSeverityEvents(corridorId?: number, limit = 25): SeverityEventsRes {
  const pool = corridorId != null ? [corridorId] : SEVERITY_SEED.map((s) => s.cid)
  const events: SeverityEvent[] = []
  for (let i = 0; i < limit; i++) {
    const cid = pool[i % pool.length]
    const r = (cid * 13 + i * 7) % 100
    let pLow = 0.2,
      pElev = 0.5,
      pCrit = 0.3,
      cls = 1,
      label: SeverityEvent['pred_label'] = 'elevated'
    if (r < 45) {
      pLow = 0.7
      pElev = 0.22
      pCrit = 0.08
      cls = 0
      label = 'low'
    } else if (r < 80) {
      pLow = 0.18
      pElev = 0.62
      pCrit = 0.2
      cls = 1
      label = 'elevated'
    } else {
      pLow = 0.07
      pElev = 0.28
      pCrit = 0.65
      cls = 2
      label = 'critical'
    }
    events.push({
      event_id: `ev-${cid}-${1000 + i}`,
      corridor_id: cid,
      pred_class: cls,
      pred_label: label,
      proba_low: pLow,
      proba_elevated: pElev,
      proba_critical: pCrit,
      top_drivers: SEVERITY_DRIVERS[(cid + i) % SEVERITY_DRIVERS.length],
    })
  }
  return { events }
}

export function getClearanceList(): ClearanceRow[] {
  return SEVERITY_SEED.map((s) => ({
    corridor_id: s.cid,
    exp_clearance_min: Number((22 + s.idx * 95).toFixed(1)),
    n_events: s.n,
  }))
}

export function getPostEvent(): PostEventReport {
  return {
    forecast: {
      overall: { mae: 1.42, bias: -0.18, picp_0_90: 0.92, n_corridors: 21 },
      per_corridor: SEVERITY_SEED.slice(0, 6).map((s) => ({
        corridor_id: s.cid,
        corridor_name: CORRIDORS[s.cid]?.name ?? null,
        bias: Number((s.idx - 0.55).toFixed(2)),
        mae: Number((1.1 + s.idx).toFixed(2)),
      })),
      under_forecast_corridors: [
        { corridor_id: 10, corridor_name: 'Mysore Road', bias: -0.62, mae: 1.91 },
        { corridor_id: 4, corridor_name: 'CBD 1', bias: -0.41, mae: 1.74 },
      ],
      over_forecast_corridors: [
        { corridor_id: 8, corridor_name: 'IRR (Thanisandra road)', bias: 0.33, mae: 1.21 },
      ],
    },
    severity: {
      overall: { accuracy: 0.79, macro_f1: 0.71, n_events: 958 },
      by_event_type: [
        { key: 'accident', n_events: 312, accuracy: 0.82, f1: 0.74 },
        { key: 'breakdown', n_events: 401, accuracy: 0.8, f1: 0.72 },
        { key: 'waterlogging', n_events: 144, accuracy: 0.74, f1: 0.66 },
        { key: 'public_event', n_events: 101, accuracy: 0.69, f1: 0.61 },
      ],
      by_event_cause: [
        { key: 'rain', n_events: 188, accuracy: 0.76, f1: 0.68 },
        { key: 'peak_congestion', n_events: 264, accuracy: 0.81, f1: 0.73 },
        { key: 'lane_blockage', n_events: 210, accuracy: 0.83, f1: 0.75 },
      ],
    },
    clearance: {
      overall: { mae_min: 8.6, bias_min: 2.1, n_events: 958 },
      per_corridor: SEVERITY_SEED.slice(0, 5).map((s) => ({
        corridor_id: s.cid,
        corridor_name: CORRIDORS[s.cid]?.name ?? null,
        mae_min: Number((6 + s.idx * 12).toFixed(1)),
        pred_min: Number((22 + s.idx * 95).toFixed(1)),
        obs_min: Number((24 + s.idx * 90).toFixed(1)),
      })),
      by_cause: [
        { key: 'public_event', mae_min: 397.0, pred_min: 41.0, obs_min: 438.0 },
        { key: 'accident', mae_min: 12.4, pred_min: 58.0, obs_min: 70.4 },
        { key: 'breakdown', mae_min: 7.1, pred_min: 44.0, obs_min: 51.1 },
      ],
      worst_corridors: [
        { corridor_id: 10, corridor_name: 'Mysore Road', mae_min: 18.2 },
        { corridor_id: 4, corridor_name: 'CBD 1', mae_min: 15.7 },
      ],
    },
    lessons: [
      {
        domain: 'clearance',
        severity: 'high',
        finding: 'Clearance for public_event off by ~397min — model under-predicts mega-event dispersal tails.',
        action: 'Add event-calendar feature + long-tail quantile head before next derby weekend.',
        rank: 1,
      },
      {
        domain: 'forecast',
        severity: 'medium',
        finding: 'Mysore Road systematically under-forecast (bias -0.62) on rain days.',
        action: 'Pre-position 2 extra PCR units on Mysore Road when rain probability > 60%.',
        rank: 2,
      },
      {
        domain: 'severity',
        severity: 'medium',
        finding: 'Waterlogging severity F1 lowest at 0.66 — confusion between elevated/critical.',
        action: 'Enrich with drainage-blackspot map; retrain severity head.',
        rank: 3,
      },
      {
        domain: 'allocation',
        severity: 'low',
        finding: 'Coverage Gini 0.21 — equitable but ORR East slightly under-served at p=18.',
        action: 'Nudge fairness weight; re-run MCLP for evening shift.',
        rank: 4,
      },
    ],
  }
}

export function getCalibration(): Calibration {
  return {
    bin_table: [
      { mean_pred_recal: 0.18, mean_obs: 0.16 },
      { mean_pred_recal: 0.39, mean_obs: 0.37 },
      { mean_pred_recal: 0.61, mean_obs: 0.63 },
      { mean_pred_recal: 0.82, mean_obs: 0.8 },
      { mean_pred_recal: 0.95, mean_obs: 0.97 },
    ],
    bin_mae_before: 0.118,
    bin_mae_after: 0.041,
    slope_before: 0.74,
    slope_after: 0.98,
  }
}

export function getDiversionsList(): DiversionsRes {
  const out: DiversionsRes = {}
  for (const s of SEVERITY_SEED) {
    const d = getDivert(s.cid)
    out[String(s.cid)] = {
      primary: d.primary,
      alt: d.alt,
      preempt: d.preempt,
      barricade: d.barricade,
      src: s.cid,
      dst: d.primary[d.primary.length - 1],
      stretch_min: Number((4 + (s.cid % 5) * 2.5).toFixed(1)),
    }
  }
  return out
}

export function getAllocation(date: string, shift: ShiftId, p = DEFAULT_P): AllocationRow[] {
  const opt = getOptimize(date, shift, p, DEFAULT_TAU, true)
  return CORRIDORS.map((c) => {
    const units = opt.placement[String(c.id)] ?? 0
    return {
      corridor_id: c.id,
      units,
      covered: units > 0,
      exp_resp_min: Number((units > 0 ? Math.max(5.5, 12 - units * 0.6) : 16.5).toFixed(1)),
    }
  })
}