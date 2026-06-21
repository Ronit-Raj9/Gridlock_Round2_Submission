import { create } from 'zustand'

export interface SavedScenario {
  id: string
  name: string
  corridor_id: number
  magnitude: number
  time: string
  coverage_pct: number
  exp_resp_min: number
}

interface ScenarioState {
  scenarios: SavedScenario[]
  activeId: string | null
  compareId: string | null
  save: (s: SavedScenario) => void
  setActive: (id: string | null) => void
  setCompare: (id: string | null) => void
}

export const useScenarioStore = create<ScenarioState>((set) => ({
  scenarios: [],
  activeId: null,
  compareId: null,
  save: (s) => set((st) => ({ scenarios: [s, ...st.scenarios].slice(0, 8) })),
  setActive: (activeId) => set({ activeId }),
  setCompare: (compareId) => set({ compareId }),
}))