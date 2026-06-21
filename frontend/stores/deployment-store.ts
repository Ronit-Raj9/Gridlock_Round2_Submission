import { create } from 'zustand'

interface DeploymentState {
  p: number
  tau: number
  robust: boolean
  placement: Record<string, number>
  dirty: boolean
  setP: (p: number) => void
  setTau: (tau: number) => void
  setRobust: (robust: boolean) => void
  setPlacement: (placement: Record<string, number>) => void
  setDirty: (dirty: boolean) => void
}

export const useDeploymentStore = create<DeploymentState>((set) => ({
  p: 8,
  tau: 6,
  robust: true,
  placement: {},
  dirty: false,
  setP: (p) => set({ p, dirty: true }),
  setTau: (tau) => set({ tau, dirty: true }),
  setRobust: (robust) => set({ robust, dirty: true }),
  setPlacement: (placement) => set({ placement }),
  setDirty: (dirty) => set({ dirty }),
}))