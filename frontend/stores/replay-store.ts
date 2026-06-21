import { create } from 'zustand'
import type { ReplaySpeed } from '@/types/voice'

interface ReplayState {
  /** Current replay clock position, epoch ms (null before first sync). */
  replay_clock_t: number | null
  playing: boolean
  speed: ReplaySpeed
  setReplayState: (
    state: Partial<Pick<ReplayState, 'replay_clock_t' | 'playing' | 'speed'>>,
  ) => void
}

export const useReplayStore = create<ReplayState>((set) => ({
  replay_clock_t: null,
  playing: false,
  speed: 16,
  setReplayState: (state) => set(state),
}))