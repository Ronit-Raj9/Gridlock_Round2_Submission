import { create } from 'zustand'
import type { FramesResponse } from '@/types/api'
import type { LiveKpis } from '@/types/voice'

interface KpiState {
  /** Single KPI authority — computed once per replay tick; null until inputs are ready. */
  display_kpis: LiveKpis | null
  setDisplayKpis: (k: LiveKpis | null) => void
  reset: () => void
}

const KPI_RESET = {
  display_kpis: null,
} as const

const KPI_NOT_READY: LiveKpis = {
  coverage_pct: null,
  exp_resp_min: null,
  units: null,
  open_incidents: null,
}

/** Scrubber p-index from operational frame hour (matches Command Center KpiStrip). */
export function scrubPFromFrameHour(
  frames: FramesResponse | undefined,
  frameHour: number,
  fallbackP: number,
): number {
  const pValues = frames?.meta?.p_values ?? [4, 6, 8, 10, 12]
  const idx = Math.min(pValues.length - 1, Math.floor(((frameHour - 6) / 16) * pValues.length))
  return pValues[idx] ?? fallbackP
}

/**
 * Frame-first KPI selector — invoked once per replay tick into `display_kpis`.
 * Returns null fields when inputs are missing (no silent zero fallbacks).
 */
export function selectKpis(args: {
  frame: { coverage_pct?: number; exp_resp_min?: number } | null | undefined
  optimize?: { coverage_pct?: number | null; exp_resp_min?: number | null } | null
  scrubP: number | null
  hasReplay: boolean
  activeEventCount: number
  unackedIncidentCount: number
}): LiveKpis {
  const coverage =
    args.frame?.coverage_pct ?? args.optimize?.coverage_pct ?? null
  const resp = args.frame?.exp_resp_min ?? args.optimize?.exp_resp_min ?? null
  const units = args.scrubP
  const open = args.hasReplay
    ? args.activeEventCount
    : args.unackedIncidentCount
  return {
    coverage_pct: coverage,
    exp_resp_min: resp,
    units,
    open_incidents: open,
  }
}

/** Explicit not-ready KPIs for voice snapshot (no silent weak derivation). */
export function kpiNotReady(): LiveKpis {
  return KPI_NOT_READY
}

export const useKpiStore = create<KpiState>((set) => ({
  ...KPI_RESET,
  setDisplayKpis: (display_kpis) => set({ display_kpis }),
  reset: () => set(KPI_RESET),
}))
