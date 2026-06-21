'use client'

import dynamic from 'next/dynamic'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { frameToForecast, mergeForecast, selectFrame } from '@/lib/api/frames'
import { BAU_BASELINE } from '@/config/constants'
import { kpiSparklinesFromFrames } from '@/lib/sparklines'
import { normalizeDiversion } from '@/lib/diversion'
import { clockLabel, deriveReplay, spanProgress } from '@/lib/replay'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useActions } from '@/hooks/use-actions'
import { useSSE } from '@/hooks/use-sse'
import { useConnection } from '@/hooks/use-connection'
import { useReplayClock } from '@/hooks/use-replay-clock'
import { useReplayAlerts } from '@/hooks/use-replay-alerts'
import { useDeploymentStore } from '@/stores/deployment-store'
import { useKpiStore } from '@/stores/kpi-store'
import { useUiStore } from '@/stores/ui-store'
import { useAlertStore } from '@/stores/alert-store'
import { PillButton } from '@/components/coinbase/primitives'
import { KpiStrip } from '@/components/cards/kpi-strip'
import { ScenarioPicker } from '@/components/controls/scenario-picker'
import { TimeScrubber } from '@/components/map/time-scrubber'
import { PredictedVsActual } from '@/components/predicted-vs-actual'
import { useMapStore } from '@/stores/map-store'
import { useReplayStore } from '@/stores/replay-store'
import type { DivertRes } from '@/types/api'

const MapCanvas = dynamic(() => import('@/components/map/map-canvas').then((m) => m.MapCanvas), {
  ssr: false,
  loading: () => (
    <div
      className="h-full min-h-0 rounded-2xl border border-[#EEF0F3] bg-[#F9FAFB]"
      style={{
        backgroundImage:
          'linear-gradient(#EEF0F3 1px, transparent 1px), linear-gradient(90deg, #EEF0F3 1px, transparent 1px)',
        backgroundSize: '24px 24px',
      }}
    />
  ),
})

const INJECT_EVENTS = [
  { id: 'rally', label: 'Political rally', corridor: 5, magnitude: 2.5 },
  { id: 'concert', label: 'Concert', corridor: 4, magnitude: 3 },
  { id: 'vip', label: 'VIP movement', corridor: 2, magnitude: 2 },
] as const

export default function CommandCenterPage() {
  const { date, shift } = useShiftContext()
  const p = useDeploymentStore((s) => s.p)
  const setDrawer = useUiStore((s) => s.setDrawer)
  const sseKpis = useKpiStore()
  const setKpis = useKpiStore((s) => s.setKpis)
  const frameHour = useMapStore((s) => s.frameHour)
  const mapPlaying = useMapStore((s) => s.playing)
  const toggleLayer = useMapStore((s) => s.toggleLayer)
  const setReplayState = useReplayStore((s) => s.setReplayState)
  const incidents = useAlertStore((s) => s.incidents)
  const [injectEvent, setInjectEvent] = useState<string>('')
  const [activeDiversion, setActiveDiversion] = useState<DivertRes | null>(null)

  useConnection()
  useSSE(date, shift)

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: frames } = useQuery({ queryKey: ['frames', date], queryFn: () => api.frames(date) })
  const { data: actionsRes } = useActions()
  const { data: liveForecast = [] } = useQuery({
    queryKey: ['forecast', date, shift],
    queryFn: () => api.forecast(date, shift),
    staleTime: 60_000,
  })

  // --- LIVE REPLAY: real ASTraM events streamed at their real (accelerated) time.
  const { data: eventsRes } = useQuery({
    queryKey: ['events', date],
    queryFn: () => api.events(date),
    staleTime: 60_000,
    // Degrade gracefully until the /events backend lands — empty replay, map intact.
    retry: 0,
  })
  const liveEventList = useMemo(() => eventsRes?.events ?? [], [eventsRes])

  const clock = useReplayClock(liveEventList, date)
  // Per-event replay state at the current clock tick (map + alerts + KPIs share it).
  const replayFrame = useMemo(() => deriveReplay(liveEventList, clock.t), [liveEventList, clock.t])
  const activeEvents = useMemo(() => replayFrame.filter((e) => e.active), [replayFrame])
  const arrivedEvents = useMemo(() => replayFrame.filter((e) => e.arrived), [replayFrame])

  // Independent pulse phase for the live-event halo (only while playing + motion ok).
  const [livePulse, setLivePulse] = useState(0)
  useEffect(() => {
    if (clock.reducedMotion || !clock.playing) return
    let raf = 0
    const tick = () => {
      setLivePulse((Date.now() % 1400) / 1400)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [clock.reducedMotion, clock.playing])

  // The clock has entered the active shift once it passes the shift's start
  // hour (proactive forecast warnings fire as the shift begins). If the day's
  // events fall outside the nominal window, the span itself gates it.
  const shiftActive = useMemo(() => {
    const startHour = shift === 1 ? 6 : shift === 2 ? 14 : 22
    return new Date(clock.t).getHours() >= startHour
  }, [clock.t, shift])

  // Fire all three alert triggers as the clock crosses them.
  useReplayAlerts({
    frame: replayFrame,
    t: clock.t,
    forecast: liveForecast,
    shiftActive,
    enabled: clock.playing || spanProgress(clock.span, clock.t) > 0,
  })

  const scrubP = useMemo(() => {
    const pValues = frames?.meta?.p_values ?? [4, 6, 8, 10, 12]
    const idx = Math.min(pValues.length - 1, Math.floor(((frameHour - 6) / 16) * pValues.length))
    return pValues[idx] ?? p
  }, [frames, frameHour, p])

  const frame = selectFrame(frames, shift, scrubP)
  // Frame risk drives the scrubber (lambda_upper per hour); the real /forecast
  // endpoint supplies the true lambda_point + conf used in the hover tooltip.
  const forecast = useMemo(
    () => mergeForecast(frame ? frameToForecast(frame) : [], liveForecast),
    [frame, liveForecast],
  )

  // Per-corridor "why" drivers straight from /actions for the tooltip.
  const driversByCorridor = useMemo(() => {
    const m = new Map<number, string[]>()
    for (const a of actionsRes?.actions ?? []) {
      if (a.why?.length) m.set(a.corridor_id, a.why)
    }
    return m
  }, [actionsRes])

  const { data: optimize } = useQuery({
    queryKey: ['optimize', date, shift, p],
    queryFn: () => api.optimize({ date, shift, p, tau: 6, robust: true }),
    enabled: !frame,
  })

  const injectMut = useMutation({
    mutationFn: (preset: (typeof INJECT_EVENTS)[number]) =>
      api.injectEvent({
        date,
        shift,
        corridor: preset.corridor,
        magnitude: preset.magnitude,
        p,
        robust: true,
      }),
    onSuccess: (data) => {
      const div = normalizeDiversion(
        data.diversions as Record<string, unknown> | null,
        data.injected_corridor,
      )
      if (div) {
        setActiveDiversion(div)
        toggleLayer('diversions')
      }
      toast.success('Scenario applied')
    },
    onError: () => toast.error('Inject failed'),
  })

  const placement = frame?.placement ?? optimize?.placement ?? {}
  const diversion = frame?.diversions ?? activeDiversion
  const coverage = sseKpis.coverage_pct ?? frame?.coverage_pct ?? optimize?.coverage_pct ?? 0
  const resp = sseKpis.exp_resp_min ?? frame?.exp_resp_min ?? optimize?.exp_resp_min ?? 0
  const baselineCov = frame?.baseline_coverage_pct ?? BAU_BASELINE.coverage_pct
  const baselineResp = frame?.baseline_exp_resp_min ?? BAU_BASELINE.exp_resp_min

  const kpiSparks = useMemo(() => kpiSparklinesFromFrames(frames, shift), [frames, shift])
  // Live KPIs from the replay clock: open = currently-active events; "today so
  // far" = arrived count. Fall back to SSE / store when no events are loaded.
  const hasReplay = liveEventList.length > 0
  const openCount = hasReplay
    ? activeEvents.length
    : sseKpis.open_incidents ?? incidents.filter((i) => !i.acked).length
  const incidentsSoFar = arrivedEvents.length

  useEffect(() => {
    setDrawer('actions', true)
  }, [setDrawer])

  // Layer A voice snapshot: sync replay clock from scrubber position.
  useEffect(() => {
    const base = new Date(`${date}T00:00:00Z`)
    base.setUTCHours(frameHour, 0, 0, 0)
    setReplayState({ replay_clock_t: base.getTime(), playing: mapPlaying })
  }, [date, frameHour, mapPlaying, setReplayState])

  useEffect(() => {
    if (!frame) return
    setKpis({
      coverage_pct: frame.coverage_pct,
      exp_resp_min: frame.exp_resp_min,
      units: scrubP,
      open_incidents: hasReplay ? openCount : incidents.filter((i) => !i.acked).length,
    })
  }, [frame, scrubP, incidents, hasReplay, openCount, setKpis])

  return (
    <div className="flex h-full min-h-0 flex-col gap-2 overflow-hidden p-3 lg:gap-2.5 lg:p-4">
      <div className="flex shrink-0 items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-base font-bold tracking-tight text-[#0A0B0D] lg:text-lg">Command Center</h1>
          <p className="truncate text-[11px] text-[#9397A0]">
            {date} · Shift {shift} · {corridors.length} corridors
            {hasReplay && ` · ${incidentsSoFar} incidents today so far`}
          </p>
        </div>
        <p className="shrink-0 font-mono text-[11px] tabular-nums text-[#9397A0]">
          {hasReplay ? `Replay ${clockLabel(clock.t)}` : `Replay ${String(frameHour).padStart(2, '0')}:00`}
        </p>
      </div>

      <div className="flex shrink-0 flex-col gap-1.5 sm:flex-row sm:items-stretch">
        <KpiStrip
          compact
          coverage={coverage}
          coverageDelta={coverage - baselineCov}
          response={resp}
          responseDelta={-(resp - baselineResp)}
          units={sseKpis.units ?? scrubP}
          openIncidents={openCount}
          coverageSpark={kpiSparks.coverage}
          responseSpark={kpiSparks.response}
          unitsSpark={kpiSparks.units}
        />

        <div className="flex shrink-0 items-center gap-2 rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-1.5 sm:min-w-[220px] lg:min-w-[260px]">
          <div className="min-w-0 flex-1">
            <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">Scenario</p>
            <ScenarioPicker
              options={INJECT_EVENTS}
              value={injectEvent}
              onChange={setInjectEvent}
              corridors={corridors}
              disabled={injectMut.isPending}
              className="mt-0.5 min-w-0"
            />
          </div>
          <PillButton
            size="sm"
            className="mt-3 h-7 shrink-0 px-3 text-xs"
            disabled={!injectEvent || injectMut.isPending}
            onClick={() => {
              const preset = INJECT_EVENTS.find((e) => e.id === injectEvent)
              if (preset) injectMut.mutate(preset)
            }}
          >
            {injectMut.isPending ? '…' : 'Apply'}
          </PillButton>
        </div>
      </div>

      <div className="hidden shrink-0 items-center gap-1.5 overflow-x-auto rounded-xl border border-[#EEF0F3] bg-white px-3 py-1.5 text-[11px] sm:flex">
        <PipelineStep label="Forecast risk" tone="learned" />
        <PipelineArrow />
        <PipelineStep label="Recommend units" tone="prescribed" />
        <PipelineArrow />
        <PipelineStep label="Barricade / divert" tone="prescribed" />
        <PipelineArrow />
        <span className="whitespace-nowrap font-medium text-[#5B616E]">
          coverage{' '}
          <span className="font-mono tabular-nums text-[#9397A0]">{baselineCov.toFixed(0)}%</span>
          <span className="mx-1 text-[#9397A0]">→</span>
          <span className="font-mono font-semibold tabular-nums text-[#098551]">{coverage.toFixed(0)}%</span>
        </span>
        {hasReplay && (
          <>
            <span className="mx-1 h-3 w-px bg-[#EEF0F3]" />
            <PredictedVsActual forecast={liveForecast} arrived={arrivedEvents} />
          </>
        )}
      </div>

      <div className="relative min-h-0 flex-1 basis-0">
        <MapCanvas
          corridors={corridors}
          forecast={forecast}
          driversByCorridor={driversByCorridor}
          placement={placement}
          incidents={incidents}
          liveEvents={activeEvents}
          livePulse={livePulse}
          diversion={diversion}
          date={date}
          shift={shift}
          className="absolute inset-0"
        />
        <TimeScrubber
          variant="floating"
          compact
          t={clock.t}
          span={clock.span}
          playing={clock.playing}
          speed={clock.speed}
          ended={clock.ended}
          reducedMotion={clock.reducedMotion}
          onToggle={clock.toggle}
          onSeek={clock.seek}
          onSpeed={clock.setSpeed}
          onRestart={clock.restart}
          className="absolute bottom-2 left-2 z-20 w-[min(100%,26rem)]"
        />
      </div>
    </div>
  )
}

function PipelineStep({ label, tone }: { label: string; tone: 'learned' | 'prescribed' }) {
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap">
      <span
        className={tone === 'learned' ? 'h-1.5 w-1.5 rounded-full bg-[#0052FF]' : 'h-1.5 w-1.5 rounded-full bg-[#0A0B0D]'}
      />
      <span className="font-medium text-[#0A0B0D]">{label}</span>
    </span>
  )
}

function PipelineArrow() {
  return <span className="text-[#9397A0]">→</span>
}