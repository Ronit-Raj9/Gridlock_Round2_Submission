import { create } from 'zustand'

interface KpiState {
  coverage_pct: number | null
  exp_resp_min: number | null
  units: number | null
  open_incidents: number | null
  setKpis: (k: Partial<Omit<KpiState, 'setKpis'>>) => void
  reset: () => void
}

export const useKpiStore = create<KpiState>((set) => ({
  coverage_pct: null,
  exp_resp_min: null,
  units: null,
  open_incidents: null,
  setKpis: (k) => set(k),
  reset: () => set({ coverage_pct: null, exp_resp_min: null, units: null, open_incidents: null }),
}))