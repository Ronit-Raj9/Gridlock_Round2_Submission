import { create } from 'zustand'
import type { LiveEvent } from '@/types/api'
import type { ReplaySpan } from '@/lib/replay'
import type { ReplaySpeed } from '@/types/voice'

export type ReplayClockHandlers = {
  seek: (t: number) => void
  setPlaying: (playing: boolean) => void
  toggle: () => void
  setSpeed: (speed: ReplaySpeed) => void
  restart: () => void
}

let clockHandlers: ReplayClockHandlers | null = null

interface ReplayState {
  /** Current replay clock position, epoch ms (null before first sync). */
  replay_clock_t: number | null
  playing: boolean
  speed: ReplaySpeed
  span: ReplaySpan | null
  ended: boolean
  reducedMotion: boolean
  /** Cached ASTraM events for deriveReplay in voice snapshot. */
  live_events: LiveEvent[]
  setReplayState: (
    state: Partial<
      Pick<
        ReplayState,
        | 'replay_clock_t'
        | 'playing'
        | 'speed'
        | 'span'
        | 'ended'
        | 'reducedMotion'
        | 'live_events'
      >
    >,
  ) => void
  registerClockHandlers: (handlers: ReplayClockHandlers | null) => void
  /** Seek replay clock to absolute epoch ms (TimeScrubber + voice). */
  seekReplay: (t: number) => void
  setPlaying: (playing: boolean) => void
  togglePlaying: () => void
  setSpeed: (speed: ReplaySpeed) => void
  restartReplay: () => void
  reset: () => void
}

const INITIAL: Pick<
  ReplayState,
  | 'replay_clock_t'
  | 'playing'
  | 'speed'
  | 'span'
  | 'ended'
  | 'reducedMotion'
  | 'live_events'
> = {
  replay_clock_t: null,
  playing: false,
  speed: 16,
  span: null,
  ended: false,
  reducedMotion: false,
  live_events: [],
}

export const useReplayStore = create<ReplayState>((set, get) => ({
  ...INITIAL,
  setReplayState: (state) => set(state),
  registerClockHandlers: (handlers) => {
    clockHandlers = handlers
  },
  seekReplay: (t) => {
    clockHandlers?.seek(t)
  },
  setPlaying: (playing) => {
    clockHandlers?.setPlaying(playing)
  },
  togglePlaying: () => {
    clockHandlers?.toggle()
  },
  setSpeed: (speed) => {
    clockHandlers?.setSpeed(speed)
  },
  restartReplay: () => {
    clockHandlers?.restart()
  },
  reset: () => {
    set({ ...INITIAL })
  },
}))
