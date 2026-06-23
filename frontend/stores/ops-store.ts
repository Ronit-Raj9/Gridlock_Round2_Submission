import { create } from 'zustand'
import type { DivertRes } from '@/types/api'
import { useDeploymentStore } from '@/stores/deployment-store'
import { useScenarioStore } from '@/stores/scenario-store'

/** Ephemeral ops UI state surfaced in Layer A voice snapshot. */
export interface OpsSnapshot {
  inject_scenario_id: string | null
  injected_diversion: DivertRes | null
  forecast_mode: 'point' | 'upper'
  forecast_selected_corridor: number | null
  closed_corridor_picker: number
  deployment_p: number
  deployment_tau: number
  deployment_robust: boolean
  deployment_placement: Record<string, number>
  scenario_active_id: string | null
  scenario_compare_id: string | null
}

interface OpsState {
  injectScenarioId: string | null
  injectedDiversion: DivertRes | null
  forecastMode: 'point' | 'upper'
  forecastSelectedCorridor: number | null
  closedCorridorPicker: number
  setInjectScenarioId: (id: string | null) => void
  setInjectedDiversion: (div: DivertRes | null) => void
  setForecastMode: (mode: 'point' | 'upper') => void
  setForecastSelectedCorridor: (id: number | null) => void
  setClosedCorridorPicker: (id: number) => void
  reset: () => void
}

const OPS_RESET = {
  injectScenarioId: null,
  injectedDiversion: null,
  forecastMode: 'upper' as const,
  forecastSelectedCorridor: null,
  closedCorridorPicker: 10,
}

/** Aggregate ops + deployment + scenario stores for voice snapshot (Layer A). */
export function selectOpsSnapshot(): OpsSnapshot {
  const ops = useOpsStore.getState()
  const dep = useDeploymentStore.getState()
  const scen = useScenarioStore.getState()
  return {
    inject_scenario_id: ops.injectScenarioId,
    injected_diversion: ops.injectedDiversion,
    forecast_mode: ops.forecastMode,
    forecast_selected_corridor: ops.forecastSelectedCorridor,
    closed_corridor_picker: ops.closedCorridorPicker,
    deployment_p: dep.p,
    deployment_tau: dep.tau,
    deployment_robust: dep.robust,
    deployment_placement: dep.placement,
    scenario_active_id: scen.activeId,
    scenario_compare_id: scen.compareId,
  }
}

export const useOpsStore = create<OpsState>((set) => ({
  ...OPS_RESET,
  setInjectScenarioId: (injectScenarioId) => set({ injectScenarioId }),
  setInjectedDiversion: (injectedDiversion) => set({ injectedDiversion }),
  setForecastMode: (forecastMode) => set({ forecastMode }),
  setForecastSelectedCorridor: (forecastSelectedCorridor) => set({ forecastSelectedCorridor }),
  setClosedCorridorPicker: (closedCorridorPicker) => set({ closedCorridorPicker }),
  reset: () => set(OPS_RESET),
}))
