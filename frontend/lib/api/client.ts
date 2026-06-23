import { API_BASE } from '@/lib/env'
import {
  DEFAULT_DATE,
  DEFAULT_P,
  DEFAULT_SHIFT,
  DEFAULT_TAU,
} from '@/config/constants'
import type { ShiftId } from '@/types/domain'
import type {
  UiSnapshot,
  VoiceCommand,
  VoiceContextRes,
  VoiceContextResult,
  InjectScenarioKind,
  VoiceTurnReq,
  VoiceTurnRes,
} from '@/types/voice'
import type {
  ActionsResponse,
  AdvisoryRes,
  AlertSettings,
  AnomaliesRes,
  AuditResponse,
  BandobastRes,
  Briefing,
  ChatResponse,
  ChatStatusRes,
  CloseCorridorReq,
  CloseCorridorRes,
  Corridor,
  BackendCorridorDetail,
  CorridorDetail,
  DivertRes,
  DraftOrderReq,
  DraftOrderRes,
  DriftResponse,
  EventsMeta,
  EventsResponse,
  ForecastRow,
  FramesResponse,
  GreenCorridorReq,
  GreenCorridorRes,
  Hotspot,
  HotspotsRes,
  Incident,
  InjectRes,
  IntegrationsResponse,
  ModelCard,
  OptimizeRes,
  RagResponse,
  ShiftPlanRes,
  SimRes,
  StaffingRow,
  SurgeRes,
  HawkesRes,
  ClearanceRes,
  Severity,
  SeverityEventsRes,
  ClearanceRow,
  PostEventReport,
  Calibration,
  DiversionsRes,
  AllocationRow,
  TriageReq,
  TriageRes,
  ValidationPack,
  ValidationResponse,
  VisionRes,
  VisionVerifyReq,
  VoiceSttReq,
  VoiceSttResponse,
  VoiceStatusRes,
  VoiceTtsReq,
  VoiceTtsResponse,
  HoysalaUnit,
} from '@/types/api'
import {
  buildCloseCorridorBackendReq,
  buildDraftOrderBackendReq,
  normalizeCloseCorridorRes,
  normalizeDraftOrderRes,
  type BackendCloseCorridorRes,
  type BackendDraftOrderRes,
} from '@/lib/api/normalize-backend'
import {
  buildGreenCorridorBackendReq,
  buildTriageBackendReq,
  denormalizeAlertSettings,
  normalizeAlertSettings,
  normalizeGreenCorridorRes,
  normalizeHoysalaUnits,
  normalizeTriageRes,
  unwrapHotspots,
} from '@/lib/api/normalize'

import { parseApiErrorMessage } from '@/lib/api/parse-error'

const SCENARIO_PRESETS: Record<
  InjectScenarioKind,
  { corridor: number; magnitude: number }
> = {
  rally: { corridor: 5, magnitude: 2.5 },
  concert: { corridor: 4, magnitude: 3 },
  vip: { corridor: 2, magnitude: 2 },
  protest: { corridor: 5, magnitude: 2.5 },
}

export interface VoiceConfirmRes {
  commands: VoiceCommand[]
  speak_text: string
  cleared: boolean
}

const voiceContextCache = new Map<string, VoiceContextRes>()

function voiceContextCacheKey(date: string, shift: ShiftId): string {
  return `${date}:${shift}`
}

class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
  ) {
    super(message)
  }
}

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!res.ok) {
    const text = await res.text().catch(() => '')
    throw new ApiError(parseApiErrorMessage(text, res.statusText), res.status)
  }
  return (await res.json()) as T
}

function normalizeAdvisory(raw: AdvisoryRes): AdvisoryRes {
  const text = raw.text ?? raw.body ?? ''
  return { ...raw, text, corridor_name: raw.corridor_name ?? 'Corridor' }
}

let corridorCache: Corridor[] | null = null

async function corridorLookup(): Promise<Corridor[]> {
  if (!corridorCache) corridorCache = await fetchJson<Corridor[]>('/corridors')
  return corridorCache
}

export const api = {
  health: () => fetchJson<{ status: string }>('/health'),

  ready: () => fetchJson<{ ready: boolean }>('/ready'),

  corridors: () => fetchJson<Corridor[]>('/corridors'),

  forecast: (date: string, shift: ShiftId) =>
    fetchJson<ForecastRow[]>(`/forecast?date=${encodeURIComponent(date)}&shift=${shift}`),

  frames: (date: string) => fetchJson<FramesResponse>(`/frames?date=${encodeURIComponent(date)}`),

  /** Real ASTraM events for a day, sorted by ts_start — drives the live replay. */
  events: (date: string) => fetchJson<EventsResponse>(`/events?date=${encodeURIComponent(date)}`),

  /** Curated best_day + selectable dates for the replay clock. */
  eventsMeta: () => fetchJson<EventsMeta>('/events/meta'),

  optimize: (body: {
    date: string
    shift: ShiftId
    p: number
    tau: number
    robust: boolean
  }) => fetchJson<OptimizeRes>('/optimize', { method: 'POST', body: JSON.stringify(body) }),

  staffing: (date: string, shift: ShiftId) =>
    fetchJson<StaffingRow[]>(`/staffing?date=${encodeURIComponent(date)}&shift=${shift}`),

  divert: (closed_corridor: number) =>
    fetchJson<DivertRes>('/divert', {
      method: 'POST',
      body: JSON.stringify({ closed_corridor }),
    }),

  incidents: (date: string, shift: ShiftId) =>
    fetchJson<{ incidents: Incident[]; source: string; date: string; shift: number }>(
      `/incidents?date=${encodeURIComponent(date)}&shift=${shift}`,
    ),

  ackIncident: (incidentId: string) =>
    fetchJson<{ ok: boolean }>(`/incidents/${encodeURIComponent(incidentId)}/ack`, { method: 'POST' }),

  briefing: (date: string, shift: ShiftId) =>
    fetchJson<Briefing>(`/briefing?date=${encodeURIComponent(date)}&shift=${shift}`),

  simulate: (body: {
    date: string
    shift: ShiftId
    placement: Record<string, number>
    p?: number
    tau?: number
    robust?: boolean
  }) => fetchJson<SimRes>('/simulate', { method: 'POST', body: JSON.stringify(body) }),

  actions: (date: string, shift: ShiftId, p?: number, tau?: number, robust?: boolean) => {
    const params = new URLSearchParams({ date, shift: String(shift) })
    if (p != null) params.set('p', String(p))
    if (tau != null) params.set('tau', String(tau))
    if (robust != null) params.set('robust', String(robust))
    return fetchJson<ActionsResponse>(`/actions?${params}`)
  },

  approveAction: (actionId: string) =>
    fetchJson<{ ok: boolean }>(`/actions/${encodeURIComponent(actionId)}/approve`, { method: 'POST' }),

  overrideAction: (actionId: string, reason: string) =>
    fetchJson<{ ok: boolean }>(`/actions/${encodeURIComponent(actionId)}/override`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),

  closeCorridor: async (
    arg: number | CloseCorridorReq,
    ctx?: Partial<Omit<CloseCorridorReq, 'closed_corridor'>>,
  ) => {
    const body: CloseCorridorReq =
      typeof arg === 'number'
        ? {
            closed_corridor: arg,
            date: ctx?.date ?? DEFAULT_DATE,
            shift: ctx?.shift ?? DEFAULT_SHIFT,
            p: ctx?.p ?? DEFAULT_P,
            tau: ctx?.tau ?? DEFAULT_TAU,
            robust: ctx?.robust ?? true,
          }
        : arg
    const backendReq = buildCloseCorridorBackendReq(body)
    const raw = await fetchJson<BackendCloseCorridorRes>('/close-corridor', {
      method: 'POST',
      body: JSON.stringify(backendReq),
    })
    return normalizeCloseCorridorRes(raw, body.closed_corridor)
  },

  draftAdvisory: async (
    corridor_id: number,
    ctx?: { date?: string; shift?: ShiftId; order_text?: string },
  ) => {
    const res = await fetchJson<AdvisoryRes>('/advisory', {
      method: 'POST',
      body: JSON.stringify({
        closed_corridor: corridor_id,
        date: ctx?.date ?? DEFAULT_DATE,
        shift: ctx?.shift ?? DEFAULT_SHIFT,
        order_text: ctx?.order_text,
      }),
    })
    return normalizeAdvisory(res)
  },

  injectScenario: (body: {
    kind: InjectScenarioKind
    corridor_id?: number
    magnitude?: number
    date?: string
    shift?: ShiftId
    p?: number
    robust?: boolean
  }) => {
    const preset = SCENARIO_PRESETS[body.kind]
    return fetchJson<InjectRes>('/inject-event', {
      method: 'POST',
      body: JSON.stringify({
        date: body.date ?? DEFAULT_DATE,
        shift: body.shift ?? DEFAULT_SHIFT,
        corridor: body.corridor_id ?? preset.corridor,
        magnitude: body.magnitude ?? preset.magnitude,
        p: body.p ?? DEFAULT_P,
        robust: body.robust ?? true,
      }),
    })
  },

  publishPlan: (opts?: {
    date?: string
    shift?: ShiftId
    placement?: Record<string, number>
    p?: number
    tau?: number
    robust?: boolean
    note?: string
  }) => {
    const payload: Record<string, unknown> = {
      date: opts?.date ?? DEFAULT_DATE,
      shift: opts?.shift ?? DEFAULT_SHIFT,
      note: opts?.note,
    }
    if (opts?.placement && Object.keys(opts.placement).length > 0) {
      payload.placement = opts.placement
    }
    if (opts?.p != null) payload.p = opts.p
    if (opts?.tau != null) payload.tau = opts.tau
    if (opts?.robust != null) payload.robust = opts.robust
    return fetchJson<{ id: string; status: string }>('/deployments', {
      method: 'POST',
      body: JSON.stringify(payload),
    })
  },

  generateBandobast: (opts?: {
    corridor_id?: number
    event_type?: string
    expected_crowd?: number
    date?: string
    shift?: ShiftId
    p?: number
  }) =>
    fetchJson<BandobastRes>('/bandobast', {
      method: 'POST',
      body: JSON.stringify({
        event_type: opts?.event_type ?? 'match',
        venue_corridor: opts?.corridor_id ?? 4,
        expected_crowd: opts?.expected_crowd ?? 25000,
        date: opts?.date ?? DEFAULT_DATE,
        shift: opts?.shift ?? DEFAULT_SHIFT,
        p: opts?.p ?? DEFAULT_P,
      }),
    }),

  draftOrder: async (body: DraftOrderReq | { corridor_id?: number; date?: string; shift?: number }) => {
    const req: DraftOrderReq =
      'context_type' in body && body.context_type != null
        ? body
        : {
            context_type: 'bandobast',
            date: body.date ?? DEFAULT_DATE,
            shift: body.shift ?? DEFAULT_SHIFT - 1,
            payload: {
              venue_corridor:
                'corridor_id' in body ? (body.corridor_id ?? 4) : 4,
            },
          }
    const backendReq = buildDraftOrderBackendReq(req)
    const raw = await fetchJson<BackendDraftOrderRes>('/draft-order', {
      method: 'POST',
      body: JSON.stringify(backendReq),
    })
    return normalizeDraftOrderRes(raw)
  },

  approveBriefing: (opts?: { date?: string; shift?: ShiftId; id?: string }) =>
    fetchJson<{ ok: boolean; id: string; status: string; published_at: string }>(
      '/briefing/approve',
      {
        method: 'POST',
        body: JSON.stringify({
          date: opts?.date ?? DEFAULT_DATE,
          shift: opts?.shift ?? DEFAULT_SHIFT,
          id: opts?.id,
        }),
      },
    ),

  surge: (date: string, shift: ShiftId) =>
    fetchJson<SurgeRes>(`/surge?date=${encodeURIComponent(date)}&shift=${shift}`),

  greenCorridorPlan: async (body: GreenCorridorReq) => {
    const backendReq = buildGreenCorridorBackendReq(body)
    const raw = await fetchJson<GreenCorridorRes>('/green-corridor/plan', {
      method: 'POST',
      body: JSON.stringify(backendReq),
    })
    return normalizeGreenCorridorRes(raw)
  },

  triage: async (bodyOrId: TriageReq | string) => {
    const body: TriageReq =
      typeof bodyOrId === 'string' ? { incident_id: bodyOrId } : bodyOrId
    const backendReq = buildTriageBackendReq(body)
    const raw = await fetchJson<TriageRes>('/triage', {
      method: 'POST',
      body: JSON.stringify(backendReq),
    })
    return normalizeTriageRes(raw)
  },

  hawkes: (date: string, shift: ShiftId) =>
    fetchJson<HawkesRes>(`/hawkes?date=${encodeURIComponent(date)}&shift=${shift}`),

  clearance: (corridorId: number, date?: string, shift?: ShiftId) => {
    const params = new URLSearchParams()
    if (date) params.set('date', date)
    if (shift != null) params.set('shift', String(shift))
    const q = params.toString()
    return fetchJson<ClearanceRes>(`/clearance/${corridorId}${q ? `?${q}` : ''}`)
  },

  visionVerify: (bodyOrId: VisionVerifyReq | string) => {
    const body: VisionVerifyReq =
      typeof bodyOrId === 'string'
        ? { image_b64: 'stub-cctv-frame', claim: `incident ${bodyOrId}` }
        : bodyOrId
    return fetchJson<VisionRes>('/vision/verify', { method: 'POST', body: JSON.stringify(body) })
  },

  getAlertSettings: async () => {
    const raw = await fetchJson<Parameters<typeof normalizeAlertSettings>[0]>('/alert-settings')
    return normalizeAlertSettings(raw)
  },

  putAlertSettings: async (body: AlertSettings) => {
    const raw = await fetchJson<Parameters<typeof normalizeAlertSettings>[0]>('/alert-settings', {
      method: 'PUT',
      body: JSON.stringify(denormalizeAlertSettings(body)),
    })
    return normalizeAlertSettings({ ...raw, channels: body.channels, updated_at: new Date().toISOString() })
  },

  hotspots: async (date: string, shift: ShiftId, k?: number) => {
    const params = new URLSearchParams({ date, shift: String(shift) })
    if (k != null) params.set('k', String(k))
    const res = await fetchJson<HotspotsRes | Hotspot[]>(`/hotspots?${params}`)
    return unwrapHotspots(res)
  },

  anomalies: (date: string, shift: ShiftId) =>
    fetchJson<AnomaliesRes>(`/anomalies?date=${encodeURIComponent(date)}&shift=${shift}`),

  validation: () => fetchJson<ValidationPack & ValidationResponse>('/validation'),

  corridorDetail: (id: number, date: string, shift: ShiftId) =>
    fetchJson<BackendCorridorDetail>(`/corridors/${id}/detail?date=${encodeURIComponent(date)}&shift=${shift}`),

  shiftPlan: (date: string) =>
    fetchJson<ShiftPlanRes>(`/shift-plan?date=${encodeURIComponent(date)}`),

  integrations: () => fetchJson<IntegrationsResponse>('/integrations'),

  integrationSync: (provider: string) =>
    fetchJson<{ ok: boolean }>(`/integrations/${encodeURIComponent(provider)}/sync`, { method: 'POST' }),

  integrationNotify: (provider: string) =>
    fetchJson<{ ok: boolean }>(`/integrations/${encodeURIComponent(provider)}/notify`, { method: 'POST' }),

  astramStatus: () =>
    fetchJson<{ connected: boolean; last_sync: string; feed: string; mode: string; push_queue_pending: number }>(
      '/integrations/astram/status',
    ),

  astramPush: (payload: Record<string, unknown> = {}) =>
    fetchJson<{ ok: boolean }>('/integrations/astram/push', {
      method: 'POST',
      body: JSON.stringify({ payload }),
    }),

  mapplsConfig: () =>
    fetchJson<{
      api_key_configured: boolean
      tile_url: string
      attribution: string
      mode: string
      last_sync: string | null
    }>('/integrations/mappls/config'),

  hoysalaUnits: async () => {
    const raw = await fetchJson<{ units: HoysalaUnit[] }>('/integrations/hoysala/units')
    return normalizeHoysalaUnits(raw)
  },

  whatsappPush: (message: string, recipients: string[] = []) =>
    fetchJson<{ ok: boolean }>('/integrations/whatsapp/push', {
      method: 'POST',
      body: JSON.stringify({ message, recipients }),
    }),

  drift: () => fetchJson<DriftResponse>('/drift'),

  ragQuery: (query: string) =>
    fetchJson<RagResponse>('/rag/query', { method: 'POST', body: JSON.stringify({ query }) }),

  voiceStatus: () => fetchJson<VoiceStatusRes>('/voice/status'),

  voiceStt: (body: VoiceSttReq) =>
    fetchJson<VoiceSttResponse>('/voice/stt', { method: 'POST', body: JSON.stringify(body) }),

  voiceTts: (body: VoiceTtsReq) =>
    fetchJson<VoiceTtsResponse>('/voice/tts', { method: 'POST', body: JSON.stringify(body) }),

  getVoiceContext: async (
    date: string,
    shift: ShiftId,
    etag?: string,
  ): Promise<VoiceContextResult> => {
    const cacheKey = voiceContextCacheKey(date, shift)
    const params = new URLSearchParams({ date, shift: String(shift) })
    const headers: Record<string, string> = { 'Content-Type': 'application/json' }
    if (etag) headers['If-None-Match'] = etag

    const res = await fetch(`${API_BASE}/voice/context?${params}`, { headers })
    if (res.status === 304) {
      return { notModified: true }
    }
    if (!res.ok) {
      const text = await res.text().catch(() => '')
      throw new ApiError(text || res.statusText, res.status)
    }
    const data = (await res.json()) as VoiceContextRes
    voiceContextCache.set(cacheKey, data)
    return { notModified: false, data }
  },

  voiceTurn: (body: VoiceTurnReq) =>
    fetchJson<VoiceTurnRes>('/voice/turn', { method: 'POST', body: JSON.stringify(body) }),

  voiceConfirm: (session_id: string, decision: 'confirm' | 'cancel') =>
    fetchJson<VoiceConfirmRes>('/voice/confirm', {
      method: 'POST',
      body: JSON.stringify({ session_id, decision }),
    }),

  chatStatus: () => fetchJson<ChatStatusRes>('/chat/status'),

  chat: (body: {
    messages: { role: 'user' | 'assistant' | 'system'; content: string }[]
    date?: string
    shift?: ShiftId
    ui_snapshot?: UiSnapshot
  }) =>
    fetchJson<ChatResponse>('/chat', {
      method: 'POST',
      body: JSON.stringify({ ...body, stream: false }),
    }),

  audit: (limit = 50) => fetchJson<AuditResponse>(`/audit?limit=${limit}`),

  modelCard: () => fetchJson<ModelCard>('/model-card'),

  /* ─── Theme 2: incident severity / clearance / post-event / calibration ─── */

  severity: () => fetchJson<Severity[]>('/severity'),

  severityEvents: (corridorId?: number, limit?: number) => {
    const params = new URLSearchParams()
    if (corridorId != null) params.set('corridor_id', String(corridorId))
    if (limit != null) params.set('limit', String(limit))
    const q = params.toString()
    return fetchJson<SeverityEventsRes>(`/severity/events${q ? `?${q}` : ''}`)
  },

  clearanceList: () => fetchJson<ClearanceRow[]>('/clearance'),

  postEvent: () => fetchJson<PostEventReport>('/post-event'),

  calibration: () => fetchJson<Calibration>('/model-card/calibration'),

  diversionsList: () => fetchJson<DiversionsRes>('/diversions'),

  allocation: (opts: { date: string; shift: ShiftId; p: number }) => {
    const params = new URLSearchParams({
      date: opts.date,
      shift: String(opts.shift),
      p: String(opts.p),
    })
    return fetchJson<AllocationRow[]>(`/allocation?${params}`)
  },
}

export { ApiError }