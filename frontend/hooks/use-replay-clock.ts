'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { LiveEvent } from '@/types/api'
import { replaySpan, type ReplaySpan } from '@/lib/replay'

export type ReplaySpeed = 1 | 4 | 16

/**
 * Base sim-seconds advanced per real-second at 1×. The whole day (06:00→22:00
 * fallback = 16 h = 57 600 s) plays in ~57 600 / BASE_RATE / 16 ≈ 120 s at 16×.
 * So BASE_RATE = 30 → ~2 min for a full shift-day at the default speed.
 */
const BASE_RATE = 30
const DEFAULT_SPEED: ReplaySpeed = 16

export interface ReplayClock {
  /** Current clock position, epoch ms. */
  t: number
  playing: boolean
  speed: ReplaySpeed
  span: ReplaySpan
  /** True once the clock has reached the end of the day. */
  ended: boolean
  /** Honest: auto-play is suppressed under prefers-reduced-motion. */
  reducedMotion: boolean
  play: () => void
  pause: () => void
  toggle: () => void
  setSpeed: (s: ReplaySpeed) => void
  /** Manual scrub to an absolute epoch-ms position (clamped to span). */
  seek: (t: number) => void
  /** Jump to start and (re)play. */
  restart: () => void
}

/**
 * A wall-clock-style replay over one day's real ASTraM events. Advances `t`
 * via requestAnimationFrame so motion is smooth and pauses when the tab is
 * hidden. Manual `seek` works whether or not auto-play is allowed.
 */
export function useReplayClock(events: LiveEvent[], date?: string): ReplayClock {
  const span = useMemo(() => replaySpan(events, date), [events, date])

  const [t, setT] = useState<number>(span.start)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeedState] = useState<ReplaySpeed>(DEFAULT_SPEED)
  const [reducedMotion, setReducedMotion] = useState(false)

  // Refs the rAF loop reads without re-subscribing every frame.
  const tRef = useRef(t)
  const speedRef = useRef<ReplaySpeed>(speed)
  const spanRef = useRef(span)
  tRef.current = t
  speedRef.current = speed
  spanRef.current = span

  // Honour prefers-reduced-motion: no auto-advance, but scrubbing still works.
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const apply = () => setReducedMotion(mq.matches)
    apply()
    mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [])

  // When the day (span) changes — e.g. date switch — rewind to its start.
  const spanKey = `${span.start}:${span.end}`
  useEffect(() => {
    setT(spanRef.current.start)
    setPlaying(false)
  }, [spanKey])

  const ended = t >= span.end

  // rAF auto-advance loop. Real elapsed ms × speed × BASE_RATE → sim ms.
  useEffect(() => {
    if (!playing) return
    let raf = 0
    let last = performance.now()
    const tick = (now: number) => {
      const dtSec = Math.min(0.25, (now - last) / 1000) // clamp tab-throttle jumps
      last = now
      const next = tRef.current + dtSec * speedRef.current * BASE_RATE * 1000
      const cap = spanRef.current.end
      if (next >= cap) {
        setT(cap)
        setPlaying(false)
        return
      }
      setT(next)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [playing])

  const play = useCallback(() => {
    setT((prev) => (prev >= spanRef.current.end ? spanRef.current.start : prev))
    setPlaying(true)
  }, [])
  const pause = useCallback(() => setPlaying(false), [])
  const toggle = useCallback(() => {
    setPlaying((p) => {
      if (!p) setT((prev) => (prev >= spanRef.current.end ? spanRef.current.start : prev))
      return !p
    })
  }, [])
  const setSpeed = useCallback((s: ReplaySpeed) => setSpeedState(s), [])
  const seek = useCallback((next: number) => {
    const { start, end } = spanRef.current
    setT(Math.min(end, Math.max(start, next)))
  }, [])
  const restart = useCallback(() => {
    setT(spanRef.current.start)
    setPlaying(true)
  }, [])

  return {
    t,
    playing,
    speed,
    span,
    ended,
    reducedMotion,
    play,
    pause,
    toggle,
    setSpeed,
    seek,
    restart,
  }
}
