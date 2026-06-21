import type { DivertRes } from '@/types/api'

/** Normalize inject/close-corridor diversion payloads for MapCanvas. */
export function normalizeDiversion(
  raw: Record<string, unknown> | DivertRes | null | undefined,
  closedCorridor?: number,
): DivertRes | null {
  if (!raw) return null
  const r = raw as DivertRes & Record<string, unknown>
  const closed = Number(r.closed_corridor ?? closedCorridor ?? 0)
  const primary = Array.isArray(r.primary) ? r.primary.map(Number) : []
  const alt = Array.isArray(r.alt) ? r.alt.map(Number) : []
  if (!closed && !primary.length) return null
  return {
    closed_corridor: closed,
    primary,
    alt,
    barricade: (r.barricade as Record<string, unknown>) ?? {},
    preempt: Array.isArray(r.preempt) ? r.preempt.map(Number) : primary,
    source: String(r.source ?? 'PRESCRIBED'),
    basis: String(r.basis ?? 'diversion plan'),
    proposal: Boolean(r.proposal ?? true),
  }
}