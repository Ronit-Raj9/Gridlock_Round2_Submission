'use client'

import dynamic from 'next/dynamic'
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { frameToForecast, mergeForecast, selectFrame } from '@/lib/api/frames'
import { BAU_BASELINE } from '@/config/constants'
import { kpiSparklinesFromFrames } from '@/lib/sparklines'
import { normalizeDiversion } from '@/lib/diversion'
import { clockLabel, deriveReplay, operationalHour, spanProgress } from '@/lib/replay'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useActions } from '@/hooks/use-actions'
import { useConnection } from '@/hooks/use-connection'
import { useReplayAlerts } from '@/hooks/use-replay-alerts'
import { useDeploymentStore } from '@/stores/deployment-store'
import { scrubPFromFrameHour, useKpiStore } from '@/stores/kpi-store'
import { useOpsStore } from '@/stores/ops-store'
import { useReplayQueries } from '@/hooks/use-voice-context'
import { useUiStore } from '@/stores/ui-store'
import { useAlertStore } from '@/stores/alert-store'
import { PillButton } from '@/components/coinbase/primitives'
import { KpiStrip } from '@/components/cards/kpi-strip'
import { ScenarioPicker } from '@/components/controls/scenario-picker'
import { TimeScrubber } from '@/components/map/time-scrubber'
import { PredictedVsActual } from '@/components/predicted-vs-actual'
import { useMapStore } from '@/stores/map-store'
import { useReplayStore } from '@/stores/replay-store'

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
  const displayKpis = useKpiStore((s) => s.display_kpis)
  const frameHour = useMapStore((s) => s.frameHour)
  const toggleLayer = useMapStore((s) => s.toggleLayer)
  const injectEvent = useOpsStore((s) => s.injectScenarioId) ?? ''
  const setInjectEvent = useOpsStore((s) => s.setInjectScenarioId)
  const activeDiversion = useOpsStore((s) => s.injectedDiversion)
  const setActiveDiversion = useOpsStore((s) => s.setInjectedDiversion)
  const replay_clock_t = useReplayStore((s) => s.replay_clock_t)
  const replaySpan = useReplayStore((s) => s.span)
  const replayPlaying = useReplayStore((s) => s.playing)
  const replaySpeed = useReplayStore((s) => s.speed)
  const replayEnded = useReplayStore((s) => s.ended)
  const replayReducedMotion = useReplayStore((s) => s.reducedMotion)
  const seekReplay = useReplayStore((s) => s.seekReplay)
  const toggleReplay = useReplayStore((s) => s.togglePlaying)
  const setReplaySpeed = useReplayStore((s) => s.setSpeed)
  const restartReplay = useReplayStore((s) => s.restartReplay)
  const incidents = useAlertStore((s) => s.incidents)

  useConnection()

  const { liveEventList, frames, optimize } = useReplayQueries()
  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: actionsRes } = useActions()
  const { data: liveForecast = [] } = useQuery({
    queryKey: ['forecast', date, shift],
    queryFn: () => api.forecast(date, shift),
    staleTime: 60_000,
  })

  const clockT = replay_clock_t ?? replaySpan?.start ?? Date.now()
  const clockSpan = replaySpan ?? { start: clockT, end: clockT }

  // Per-event replay state at the current clock tick (map + alerts + KPIs share it).
  const replayFrame = useMemo(() => deriveReplay(liveEventList, clockT), [liveEventList, clockT])
  const activeEvents = useMemo(() => replayFrame.filter((e) => e.active), [replayFrame])
  const arrivedEvents = useMemo(() => replayFrame.filter((e) => e.arrived), [replayFrame])

  // Independent pulse phase for the live-event halo (only while playing + motion ok).
  const [livePulse, setLivePulse] = useState(0)
  useEffect(() => {
    if (replayReducedMotion || !replayPlaying) return
    let raf = 0
    const tick = () => {
      setLivePulse((Date.now() % 1400) / 1400)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [replayReducedMotion, replayPlaying])

  // The clock has entered the active shift once it passes the shift's start
  // hour (proactive forecast warnings fire as the shift begins). If the day's
  // events fall outside the nominal window, the span itself gates it.
  const shiftActive = useMemo(() => {
    const startHour = shift === 1 ? 6 : shift === 2 ? 14 : 22
    return operationalHour(clockT) >= startHour
  }, [clockT, shift])

  // Fire all three alert triggers as the clock crosses them.
  useReplayAlerts({
    frame: replayFrame,
    t: clockT,
    forecast: liveForecast,
    shiftActive,
    enabled: replayPlaying || spanProgress(clockSpan, clockT) > 0,
  })

  const scrubP = useMemo(
    () => scrubPFromFrameHour(frames, frameHour, p),
    [frames, frameHour, p],
  )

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

  const injectMut = useMutation({
    mutationFn: (preset: (typeof INJECT_EVENTS)[number]) =>
      api.injectScenario({
        kind: preset.id,
        corridor_id: preset.corridor,
        magnitude: preset.magnitude,
        date,
        shift,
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
  const hasReplay = liveEventList.length > 0
  const kpis = displayKpis
  const kpisReady = kpis != null
  const coverage = kpis?.coverage_pct ?? 0
  const resp = kpis?.exp_resp_min ?? 0
  const openCount = kpis?.open_incidents ?? 0
  const baselineCov = frame?.baseline_coverage_pct ?? BAU_BASELINE.coverage_pct
  const baselineResp = frame?.baseline_exp_resp_min ?? BAU_BASELINE.exp_resp_min

  const kpiSparks = useMemo(() => kpiSparklinesFromFrames(frames, shift), [frames, shift])
  const incidentsSoFar = arrivedEvents.length

  useEffect(() => {
    setDrawer('actions', true)
  }, [setDrawer])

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
          {hasReplay ? `Replay ${clockLabel(clockT)}` : `Replay ${String(frameHour).padStart(2, '0')}:00`}
        </p>
      </div>

      <div className="flex shrink-0 flex-col gap-1.5 sm:flex-row sm:items-stretch">
        {kpisReady ? (
          <KpiStrip
            compact
            coverage={coverage}
            coverageDelta={coverage - baselineCov}
            response={resp}
            responseDelta={-(resp - baselineResp)}
            units={kpis.units ?? scrubP}
            openIncidents={openCount}
            coverageSpark={kpiSparks.coverage}
            responseSpark={kpiSparks.response}
            unitsSpark={kpiSparks.units}
          />
        ) : (
          <div className="flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-dashed border-[#EEF0F3] bg-white px-3 py-2 text-[11px] text-[#9397A0]">
            Loading KPIs…
          </div>
        )}

        <div className="flex shrink-0 items-center gap-2 rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-1.5 sm:min-w-[220px] lg:min-w-[260px]">
          <div className="min-w-0 flex-1">
            <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">Scenario</p>
            <ScenarioPicker
              options={INJECT_EVENTS}
              value={injectEvent}
              onChange={(id) => setInjectEvent(id || null)}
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
          <span className="font-mono font-semibold tabular-nums text-[#098551]">
            {kpisReady ? `${coverage.toFixed(0)}%` : '—'}
          </span>
        </span>
        {hasReplay && (
          <>
            <span className="mx-1 h-3 w-px bg-[#EEF0F3]" />
            <PredictedVsActual forecast={liveForecast} arrived={arrivedEvents} />
          </>
        )}
      </div>

      <div className="relative min-h-[360px] flex-1 basis-0 lg:min-h-[50vh]">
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
          t={clockT}
          span={clockSpan}
          playing={replayPlaying}
          speed={replaySpeed}
          ended={replayEnded}
          reducedMotion={replayReducedMotion}
          onToggle={toggleReplay}
          onSeek={seekReplay}
          onSpeed={setReplaySpeed}
          onRestart={restartReplay}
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