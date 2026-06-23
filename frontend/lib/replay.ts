import type { LiveEvent } from '@/types/api'

/** A real ASTraM event with parsed epoch-ms timestamps + live replay flags. */
export interface ReplayEvent extends LiveEvent {
  startMs: number
  /** Effective resolve time: resolved_at ?? ts_end ?? start + DEFAULT_DURATION_MS. */
  endMs: number
  arrived: boolean
  active: boolean
  /** True only briefly after arrival (drives the map pulse). */
  justArrived: boolean
  /** Minutes the event has been active at clock t (sim time). */
  ageMin: number
}

/** Inclusive day-span the clock sweeps over. */
export interface ReplaySpan {
  start: number
  end: number
}

/** Fallback active duration when an event has no resolve / end timestamp. */
export const DEFAULT_DURATION_MS = 30 * 60_000
/** Window after ts_start during which an event counts as "just arrived". */
export const JUST_ARRIVED_MS = 90_000
/** Day-span fallback when a date has no usable events (06:00–22:00 local). */
const FALLBACK_START_HOUR = 6
const FALLBACK_END_HOUR = 22

function parseMs(iso: string | null | undefined): number | null {
  if (!iso) return null
  const ms = Date.parse(iso)
  return Number.isFinite(ms) ? ms : null
}

/** Build the day-span [min ts_start, max effective end] from real events. */
export function replaySpan(events: LiveEvent[], date?: string): ReplaySpan {
  let min = Infinity
  let max = -Infinity
  for (const e of events) {
    const s = parseMs(e.ts_start)
    if (s == null) continue
    const end = parseMs(e.resolved_at) ?? parseMs(e.ts_end) ?? s + DEFAULT_DURATION_MS
    if (s < min) min = s
    if (end > max) max = end
  }
  if (Number.isFinite(min) && Number.isFinite(max) && max > min) {
    return { start: min, end: max }
  }
  // Fallback: a daytime window anchored on the selected date (or today).
  const base = date ? new Date(`${date}T00:00:00`) : new Date()
  if (Number.isNaN(base.getTime())) base.setTime(Date.now())
  const start = new Date(base)
  start.setHours(FALLBACK_START_HOUR, 0, 0, 0)
  const end = new Date(base)
  end.setHours(FALLBACK_END_HOUR, 0, 0, 0)
  return { start: start.getTime(), end: end.getTime() }
}

/**
 * Derive per-event replay state at clock time `t` (epoch ms). Pure — the map,
 * alerts and KPIs all consume the same frame so they never drift apart.
 */
export function deriveReplay(events: LiveEvent[], t: number): ReplayEvent[] {
  const out: ReplayEvent[] = []
  for (const e of events) {
    const startMs = parseMs(e.ts_start)
    if (startMs == null) continue
    const endMs = parseMs(e.resolved_at) ?? parseMs(e.ts_end) ?? startMs + DEFAULT_DURATION_MS
    const arrived = startMs <= t
    const active = arrived && t < endMs
    out.push({
      ...e,
      startMs,
      endMs,
      arrived,
      active,
      justArrived: arrived && t - startMs <= JUST_ARRIVED_MS,
      ageMin: active ? Math.max(0, (t - startMs) / 60_000) : 0,
    })
  }
  return out
}

/** Fraction [0,1] of how far `t` has progressed through a span. */
export function spanProgress(span: ReplaySpan, t: number): number {
  const total = span.end - span.start
  if (total <= 0) return 0
  return Math.min(1, Math.max(0, (t - span.start) / total))
}

const IST = 'Asia/Kolkata'

/**
 * Map epoch-ms → operational hour 0–23 in IST (Asia/Kolkata).
 * Single authority for replay scrubber, frame hour, KPI scrub-P, and voice snapshot.
 * Voice seek (`set_frame_hour` / seekReplay): use `operationalHourEpoch(date, hour)` —
 * do NOT use `Date.setUTCHours` (that caused UTC/IST drift vs the on-screen scrubber).
 */
export function operationalHour(t: number): number {
  if (!Number.isFinite(t)) return 0
  try {
    const parts = new Intl.DateTimeFormat('en-IN', {
      timeZone: IST,
      hour: 'numeric',
      hour12: false,
    }).formatToParts(new Date(t))
    const raw = parts.find((p) => p.type === 'hour')?.value ?? '0'
    const h = parseInt(raw, 10)
    return h === 24 ? 0 : h
  } catch {
    return 0
  }
}

/** Epoch-ms at `hour`:00 IST on calendar `date` (YYYY-MM-DD). For voice seek by hour. */
export function operationalHourEpoch(date: string, hour: number): number {
  const h = Math.min(23, Math.max(0, Math.floor(hour)))
  const ms = Date.parse(`${date}T${String(h).padStart(2, '0')}:00:00+05:30`)
  return Number.isFinite(ms) ? ms : Date.now()
}

/** Map epoch-ms → "HH:MM" in IST for honest on-clock display. */
export function clockLabel(t: number): string {
  if (!Number.isFinite(t)) return '--:--'
  try {
    return new Date(t).toLocaleTimeString('en-IN', {
      timeZone: IST,
      hour: '2-digit',
      minute: '2-digit',
      hour12: false,
    })
  } catch {
    return '--:--'
  }
}
