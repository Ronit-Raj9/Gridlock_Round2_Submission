import type {
  AlertSettings,
  GreenCorridorReq,
  GreenCorridorRes,
  HoysalaUnit,
  Hotspot,
  HotspotsRes,
  TriageReq,
  TriageRes,
} from '@/types/api'
import type { Corridor } from '@/types/api'

/** Backend GET /hotspots → flat list for UI */
export function unwrapHotspots(res: HotspotsRes | Hotspot[]): Hotspot[] {
  return Array.isArray(res) ? res : res.hotspots
}

type BackendAlertThresholds = { watch: number; warning: number; critical: number }

type RawAlertSettingsInput = {
  thresholds: BackendAlertThresholds | AlertSettings['thresholds']
  ack_fatigue_min?: number
  ack_fatigue_minutes?: number
  channels?: string[]
  updated_at?: string
}

export function normalizeAlertSettings(raw: RawAlertSettingsInput): AlertSettings {
  const th = raw.thresholds
  const hasRatioKeys = 'watch_ratio' in th
  return {
    thresholds: hasRatioKeys
      ? th
      : {
          watch_ratio: th.watch ?? 1.5,
          warning_ratio: th.warning ?? 3.0,
          critical_ratio: th.critical ?? 6.0,
        },
    ack_fatigue_min: raw.ack_fatigue_min ?? raw.ack_fatigue_minutes ?? 15,
    channels: raw.channels ?? ['sse', 'toast', 'whatsapp'],
    updated_at: raw.updated_at,
  }
}

export function denormalizeAlertSettings(ui: AlertSettings): {
  thresholds: BackendAlertThresholds
  ack_fatigue_minutes: number
} {
  return {
    thresholds: {
      watch: ui.thresholds.watch_ratio,
      warning: ui.thresholds.warning_ratio,
      critical: ui.thresholds.critical_ratio,
    },
    ack_fatigue_minutes: ui.ack_fatigue_min,
  }
}

export function buildGreenCorridorBackendReq(body: GreenCorridorReq): GreenCorridorReq {
  return {
    origin_corridor: body.origin_corridor,
    dest_corridor: body.dest_corridor,
    priority: body.priority,
    conflict_corridor: body.conflict_corridor,
  }
}

type BackendGreenCorridorRes = GreenCorridorRes

export function normalizeGreenCorridorRes(raw: BackendGreenCorridorRes): GreenCorridorRes {
  return raw
}

export function buildTriageBackendReq(body: TriageReq): {
  incident_id: string
  description?: string
} {
  const incident_id =
    body.incident_id?.trim() ||
    body.source?.trim() ||
    `inc-${Date.now()}`
  const description =
    body.description?.trim() ||
    body.text?.trim() ||
    undefined
  return { incident_id, description }
}

type BackendTriageRes = TriageRes

export function normalizeTriageRes(raw: BackendTriageRes): TriageRes {
  const incident_type = raw.incident_type ?? raw.category ?? 'Unplanned micro-event'
  const category = raw.category ?? incident_type
  const route_to = raw.route_to ?? 'Sector officer'
  return {
    ...raw,
    incident_type,
    category,
    route_to,
    summary:
      raw.summary ??
      `Classified as ${incident_type} (${raw.priority}) from incoming report.`,
    suggested_actions: raw.suggested_actions ?? [],
    mode: raw.mode ?? 'rules',
  }
}

type BackendHoysalaUnitsRes = {
  units: Array<{
    unit_id: string
    corridor_id: number
    lat: number
    lon: number
    status: string
  }>
}

export function normalizeHoysalaUnits(raw: BackendHoysalaUnitsRes | HoysalaUnit[]): HoysalaUnit[] {
  const units = Array.isArray(raw) ? raw : raw.units
  return units.map((u) => ({
    unit_id: u.unit_id ?? (u as HoysalaUnit).id ?? 'HOY-000',
    corridor_id: u.corridor_id ?? 0,
    lat: u.lat,
    lon: u.lon,
    status: u.status,
    id: u.unit_id ?? (u as HoysalaUnit).id,
    callsign: (u as HoysalaUnit).callsign ?? u.unit_id,
  }))
}