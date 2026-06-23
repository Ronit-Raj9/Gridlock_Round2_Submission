'use client'

import { useQuery } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo, useRef } from 'react'
import { api } from '@/lib/api/client'
import { selectFrame } from '@/lib/api/frames'
import { deriveReplay, operationalHour, type ReplaySpan } from '@/lib/replay'
import { useAlertStore } from '@/stores/alert-store'
import {
  kpiNotReady,
  scrubPFromFrameHour,
  selectKpis,
  useKpiStore,
} from '@/stores/kpi-store'
import { useMapStore } from '@/stores/map-store'
import { useDeploymentStore } from '@/stores/deployment-store'
import { useReplayStore } from '@/stores/replay-store'
import { useUiStore } from '@/stores/ui-store'
import { selectOpsSnapshot, useOpsStore } from '@/stores/ops-store'
import { useReplayClock } from '@/hooks/use-replay-clock'
import { useSSE } from '@/hooks/use-sse'
import type { FramesResponse, LiveEvent } from '@/types/api'
import type { LiveKpis, ReplaySpeed, UiSnapshot } from '@/types/voice'
import type { ShiftId } from '@/types/domain'

/** Backend canonical incident id: `inc-{date}-{shift_internal}-{corridor_id}`. */
export function canonicalIncidentId(date: string, shift: ShiftId, corridor: number): string {
  return `inc-${date}-${shift - 1}-${corridor}`
}

/**
 * Unacked incidents visible at replay clock `t`, normalized to backend canonical ids
 * (`inc-{date}-{shift_internal}-{corridor}`) for Layer B / HITL alignment.
 */
export function activeIncidentIdsAtT(
  events: LiveEvent[],
  t: number,
  date: string,
  shift: ShiftId,
  incidents: { id: string; corridor: number; acked: boolean; ts?: string }[],
  dismissed: Set<string>,
): string[] {
  const frame =
    events.length > 0 && Number.isFinite(t) ? deriveReplay(events, t) : []
  const activeCorridors = new Set<number>()
  for (const e of frame) {
    if (e.active && e.corridor_id != null) activeCorridors.add(e.corridor_id)
  }

  const ids = new Set<string>()
  for (const i of incidents) {
    if (i.acked || dismissed.has(i.id)) continue

    let visible = false
    if (i.id.startsWith('inc-')) {
      const tsMs = i.ts ? Date.parse(i.ts) : NaN
      visible = !Number.isFinite(tsMs) || tsMs <= t
    } else if (i.id.startsWith('ev-') || i.id.startsWith('esc-')) {
      visible = activeCorridors.has(i.corridor)
    } else if (i.id.startsWith('fc-')) {
      visible = true
    } else {
      visible = true
    }

    if (visible) ids.add(canonicalIncidentId(date, shift, i.corridor))
  }
  return [...ids]
}

export type SyncReplaySnapshotArgs = {
  t: number
  playing: boolean
  speed: ReplaySpeed
  span: ReplaySpan
  ended: boolean
  reducedMotion: boolean
  live_events: LiveEvent[]
  frames: FramesResponse | undefined
  optimize: { coverage_pct?: number | null; exp_resp_min?: number | null } | null | undefined
  shift: ShiftId
  date: string
  p: number
}

/**
 * Atomically sync replay clock, map frame hour, and display KPIs for one tick.
 * All store writes happen synchronously — no interleaved weaker derivations.
 */
export function syncReplaySnapshot(args: SyncReplaySnapshotArgs) {
  const frameHour = operationalHour(args.t)
  const unacked = useAlertStore.getState().incidents.filter((i) => !i.acked).length
  const hasReplay = args.live_events.length > 0
  const activeEventCount = deriveReplay(args.live_events, args.t).filter((e) => e.active).length

  let display_kpis: LiveKpis | null = null
  if (args.frames) {
    const scrubP = scrubPFromFrameHour(args.frames, frameHour, args.p)
    const frame = selectFrame(args.frames, args.shift, scrubP)
    display_kpis = selectKpis({
      frame,
      optimize: args.optimize,
      scrubP,
      hasReplay,
      activeEventCount,
      unackedIncidentCount: unacked,
    })
  }

  useReplayStore.getState().setReplayState({
    replay_clock_t: args.t,
    playing: args.playing,
    speed: args.speed,
    span: args.span,
    ended: args.ended,
    reducedMotion: args.reducedMotion,
    live_events: args.live_events,
  })
  useMapStore.getState().setFrameHour(frameHour)
  useKpiStore.getState().setDisplayKpis(display_kpis)
}

/** Layer A snapshot with ops context (F13: extend UiSnapshot type). */
export type UiSnapshotWithOps = UiSnapshot & { ops: ReturnType<typeof selectOpsSnapshot> }

/**
 * Single voice snapshot authority — reads Zustand getState().
 * KPIs come from `display_kpis` only; null means not ready (no silent frame-less fallback).
 */
export function buildVoiceSnapshot(args: { pathname?: string } = {}): UiSnapshotWithOps {
  const ui = useUiStore.getState()
  const map = useMapStore.getState()
  const kpi = useKpiStore.getState()
  const alert = useAlertStore.getState()
  const replay = useReplayStore.getState()

  const path =
    args.pathname ?? (typeof window !== 'undefined' ? window.location.pathname : '/')

  const t = replay.replay_clock_t
  const events = replay.live_events

  const live_kpis: LiveKpis = kpi.display_kpis ?? kpiNotReady()
  const frame_hour = t != null ? operationalHour(t) : map.frameHour

  return {
    pathname: path,
    date: ui.date,
    shift: ui.shift,
    drawer: ui.drawer,
    drawer_open: ui.drawerOpen,
    selected_corridor: ui.selectedCorridor,
    selected_incident: ui.selectedIncident,
    map: {
      lon: map.longitude,
      lat: map.latitude,
      zoom: map.zoom,
      frame_hour,
      layers: { ...map.layers },
    },
    connection_live: ui.connectionLive,
    replay_clock_t: t != null ? new Date(t).toISOString() : null,
    playing: replay.playing,
    speed: replay.speed,
    live_kpis,
    active_incident_ids:
      t != null
        ? activeIncidentIdsAtT(events, t, ui.date, ui.shift, alert.incidents, alert.dismissed)
        : activeIncidentIdsAtT([], 0, ui.date, ui.shift, alert.incidents, alert.dismissed),
    ops: selectOpsSnapshot(),
  }
}

/** Non-hook snapshot builder for voice orb / executor (delegates to buildVoiceSnapshot). */
export function getUiSnapshot(pathname?: string): UiSnapshotWithOps {
  return buildVoiceSnapshot({ pathname })
}

/** Shared replay data queries (React Query dedupes across callers). */
export function useReplayQueries() {
  const date = useUiStore((s) => s.date)
  const shift = useUiStore((s) => s.shift)
  const p = useDeploymentStore((s) => s.p)

  const { data: eventsRes } = useQuery({
    queryKey: ['events', date],
    queryFn: () => api.events(date),
    staleTime: 60_000,
    retry: 0,
  })
  const liveEventList = useMemo(() => eventsRes?.events ?? [], [eventsRes])

  const { data: frames } = useQuery({
    queryKey: ['frames', date],
    queryFn: () => api.frames(date),
    staleTime: 60_000,
  })

  const { data: optimize } = useQuery({
    queryKey: ['optimize', date, shift, p],
    queryFn: () => api.optimize({ date, shift, p, tau: 6, robust: true }),
    staleTime: 60_000,
  })

  return { liveEventList, frames, optimize, date, shift, p }
}

/** Shared replay session: clock + atomic store sync + global SSE (call once at app shell). */
export function useReplaySession() {
  const { liveEventList, frames, optimize, date, shift, p } = useReplayQueries()
  const unackedCount = useAlertStore((s) => s.incidents.filter((i) => !i.acked).length)
  const registerClockHandlers = useReplayStore((s) => s.registerClockHandlers)
  const resetKpis = useKpiStore((s) => s.reset)
  const resetAlerts = useAlertStore((s) => s.reset)
  const resetReplay = useReplayStore((s) => s.reset)
  const resetOps = useOpsStore((s) => s.reset)
  const setPlacement = useDeploymentStore((s) => s.setPlacement)

  const contextKey = `${date}:${shift}`
  const prevContext = useRef(contextKey)

  const clock = useReplayClock(liveEventList, date)

  useSSE(date, shift)

  const syncArgsRef = useRef<SyncReplaySnapshotArgs | null>(null)
  syncArgsRef.current = {
    t: clock.t,
    playing: clock.playing,
    speed: clock.speed,
    span: clock.span,
    ended: clock.ended,
    reducedMotion: clock.reducedMotion,
    live_events: liveEventList,
    frames,
    optimize,
    shift,
    date,
    p,
  }

  const syncAt = useCallback((t: number) => {
    const base = syncArgsRef.current
    if (!base) return
    syncReplaySnapshot({ ...base, t })
  }, [])

  useEffect(() => {
    if (prevContext.current === contextKey) return
    prevContext.current = contextKey
    resetKpis()
    resetAlerts()
    resetReplay()
    resetOps()
  }, [contextKey, resetKpis, resetAlerts, resetReplay, resetOps])

  useEffect(() => {
    if (optimize?.placement && Object.keys(optimize.placement).length > 0) {
      setPlacement(optimize.placement)
    }
  }, [optimize, setPlacement])

  useEffect(() => {
    registerClockHandlers({
      seek: (t) => {
        clock.seek(t)
        syncAt(t)
      },
      setPlaying: (playing) => (playing ? clock.play() : clock.pause()),
      toggle: clock.toggle,
      setSpeed: clock.setSpeed,
      restart: () => {
        const start = syncArgsRef.current?.span.start ?? clock.span.start
        clock.restart()
        syncAt(start)
      },
    })
  }, [
    clock.seek,
    clock.play,
    clock.pause,
    clock.toggle,
    clock.setSpeed,
    clock.restart,
    clock.span.start,
    registerClockHandlers,
    syncAt,
  ])

  useEffect(() => {
    syncAt(clock.t)
  }, [
    clock.t,
    clock.playing,
    clock.speed,
    clock.span,
    clock.ended,
    clock.reducedMotion,
    liveEventList,
    frames,
    optimize,
    shift,
    date,
    p,
    unackedCount,
    syncAt,
  ])
}

/** Thin provider — delegates replay session + global SSE to useReplaySession. */
export function VoiceContextProvider({ children }: { children: React.ReactNode }) {
  useReplaySession()
  return children
}
