import { API_BASE } from '@/lib/env'
import type { ShiftId } from '@/types/domain'
import type {
  UiSnapshot,
  VoiceContextRes,
  VoiceContextResult,
  VoiceTurnReq,
  VoiceTurnRes,
} from '@/types/voice'
import type {
  ActionsResponse,
  AdvisoryReq,
  AdvisoryRes,
  AlertSettings,
  AnomaliesRes,
  AuditResponse,
  BandobastReq,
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

  injectEvent: (body: {
    date: string
    shift: ShiftId
    corridor: number
    magnitude?: number
    p?: number
    robust?: boolean
  }) => fetchJson<InjectRes>('/inject-event', { method: 'POST', body: JSON.stringify(body) }),

  simulate: (body: {
    date: string
    shift: ShiftId
    placement: Record<string, number>
    p?: number
    tau?: number
    robust?: boolean
  }) => fetchJson<SimRes>('/simulate', { method: 'POST', body: JSON.stringify(body) }),

  publishDeployment: (body: {
    date: string
    shift: ShiftId
    placement: Record<string, number>
    note?: string
  }) => fetchJson<{ id: string; status: string }>('/deployments', { method: 'POST', body: JSON.stringify(body) }),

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

  closeCorridor: (body: CloseCorridorReq) =>
    fetchJson<CloseCorridorRes>('/close-corridor', { method: 'POST', body: JSON.stringify(body) }),

  bandobast: (body: BandobastReq) =>
    fetchJson<BandobastRes>('/bandobast', {
      method: 'POST',
      body: JSON.stringify({
        event_type: body.event_type,
        venue_corridor: body.venue_corridor ?? body.corridor_id,
        expected_crowd: body.expected_crowd ?? body.crowd ?? 25000,
        date: body.date,
        shift: body.shift,
        p: body.p,
      }),
    }),

  advisory: async (body: AdvisoryReq | number) => {
    const res = await fetchJson<AdvisoryRes>('/advisory', {
      method: 'POST',
      body: JSON.stringify(typeof body === 'number' ? { closed_corridor: body } : body),
    })
    return normalizeAdvisory(res)
  },

  draftOrder: (body: DraftOrderReq) =>
    fetchJson<DraftOrderRes>('/draft-order', { method: 'POST', body: JSON.stringify(body) }),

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

  triage: async (body: TriageReq) => {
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

  visionVerify: (body: VisionVerifyReq) =>
    fetchJson<VisionRes>('/vision/verify', { method: 'POST', body: JSON.stringify(body) }),

  getAlertSettings: async () => {
    const raw = await fetchJson<AlertSettings & { ack_fatigue_minutes?: number }>('/alert-settings')
    return normalizeAlertSettings(raw)
  },

  putAlertSettings: async (body: AlertSettings) => {
    const raw = await fetchJson<AlertSettings & { ack_fatigue_minutes?: number }>('/alert-settings', {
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
    const params = new URLSearchParams({ date, shift: String(shift) })
    const headers: Record<string, string> = { 'Content-Type': 'application/json' }
    if (etag) headers['If-None-Match'] = etag

    const res = await fetch(`${API_BASE}/voice/context?${params}`, { headers })
    if (res.status === 304) return { notModified: true }
    if (!res.ok) {
      const text = await res.text().catch(() => '')
      throw new ApiError(text || res.statusText, res.status)
    }
    const data = (await res.json()) as VoiceContextRes
    return { notModified: false, data }
  },

  voiceTurn: (body: VoiceTurnReq) =>
    fetchJson<VoiceTurnRes>('/voice/turn', { method: 'POST', body: JSON.stringify(body) }),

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
}

export { ApiError }