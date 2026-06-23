'use client'

import dynamic from 'next/dynamic'
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { corridorName } from '@/lib/corridor-helpers'
import { SCENARIO_PRESETS } from '@/config/presets'
import { normalizeDiversion } from '@/lib/diversion'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useSSE } from '@/hooks/use-sse'
import { useDeploymentStore } from '@/stores/deployment-store'
import { useScenarioStore } from '@/stores/scenario-store'
import { useAlertStore } from '@/stores/alert-store'
import { useMapStore } from '@/stores/map-store'
import { PillButton } from '@/components/coinbase/primitives'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { cn } from '@/lib/utils'

const MapCanvas = dynamic(() => import('@/components/map/map-canvas').then((m) => m.MapCanvas), {
  ssr: false,
  loading: () => (
    <div
      className="h-full min-h-0 rounded-lg border border-[#EEF0F3] bg-[#F9FAFB]"
      style={{
        backgroundImage:
          'linear-gradient(#EEF0F3 1px, transparent 1px), linear-gradient(90deg, #EEF0F3 1px, transparent 1px)',
        backgroundSize: '24px 24px',
      }}
    />
  ),
})

const fieldClass =
  'h-9 w-full rounded-lg border border-[#EEF0F3] bg-white px-3 text-sm transition-colors focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]'

export default function SimulatePage() {
  const { date, shift } = useShiftContext()
  const defaultP = useDeploymentStore((s) => s.p)
  const [corridor, setCorridor] = useState(4)
  const [magnitude, setMagnitude] = useState(3)
  const [time, setTime] = useState('19:00')
  const { scenarios, save, activeId, compareId, setActive, setCompare } = useScenarioStore()
  const incidents = useAlertStore((s) => s.incidents)
  const toggleLayer = useMapStore((s) => s.toggleLayer)
  const [injectResult, setInjectResult] = useState<Awaited<ReturnType<typeof api.injectScenario>> | null>(null)
  const [simResult, setSimResult] = useState<Awaited<ReturnType<typeof api.simulate>> | null>(null)

  useSSE(date, shift)

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })

  const diversion = useMemo(
    () =>
      injectResult
        ? normalizeDiversion(
            injectResult.diversions as Record<string, unknown> | null,
            injectResult.injected_corridor,
          )
        : null,
    [injectResult],
  )

  useEffect(() => {
    if (!diversion) return
    const layers = useMapStore.getState().layers
    if (!layers.diversions) toggleLayer('diversions')
  }, [diversion, toggleLayer])

  const injectMut = useMutation({
    mutationFn: () =>
      api.injectScenario({
        kind: 'concert',
        corridor_id: corridor,
        magnitude,
        date,
        shift,
        p: defaultP,
        robust: true,
      }),
    onSuccess: async (data) => {
      setInjectResult(data)
      const sim = await api.simulate({
        date,
        shift,
        placement: data.placement,
        p: defaultP,
        tau: 6,
        robust: true,
      })
      setSimResult(sim)
      toast.success('Scenario injected & re-solved')
    },
    onError: () => toast.error('Inject failed — is backend running?'),
  })

  const active = scenarios.find((s) => s.id === activeId)
  const compare = scenarios.find((s) => s.id === compareId)
  const bau = simResult?.vs_baselines?.no_action

  const coveragePrahar = simResult?.coverage ?? injectResult?.coverage_pct
  const respPrahar = simResult?.exp_resp ?? injectResult?.exp_resp_min

  return (
    <PageScaffold
      title="What-if Simulation Lab"
      subtitle="POST /inject-event + /simulate — analytical Larson estimate"
      meta={
        <p className="hidden font-mono text-[11px] tabular-nums text-[#9397A0] sm:block">
          {date} · S{shift}
        </p>
      }
    >
      <div className="grid min-h-0 flex-1 grid-cols-1 gap-2.5 xl:grid-cols-[minmax(0,1fr)_minmax(280px,320px)]">
        <Panel
          title="Scenario map"
          meta={
            injectResult ? (
              <span className="text-[10px] font-medium text-[#098551]">Injected</span>
            ) : (
              <span className="text-[10px] text-[#9397A0]">Build a scenario →</span>
            )
          }
          className="min-h-[360px] xl:min-h-0"
          bodyClassName="p-2"
        >
          <MapCanvas
            corridors={corridors}
            forecast={
              injectResult
                ? Object.entries(injectResult.risk).map(([id, v]) => ({
                    corridor_id: Number(id),
                    lambda_point: v * 0.7,
                    lambda_upper: v,
                    conf: 0.917,
                    basis: 'LEARNED',
                  }))
                : []
            }
            placement={injectResult?.placement}
            incidents={incidents}
            diversion={diversion}
            className="h-full min-h-[320px]"
          />
        </Panel>

        <div className="scroll-pane flex min-h-0 flex-col gap-2.5">
          <Panel title="Scenario builder" bodyClassName="space-y-2.5 p-3">
            <div>
              <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-[#9397A0]">
                Corridor
              </label>
              <select value={corridor} onChange={(e) => setCorridor(Number(e.target.value))} className={fieldClass}>
                {corridors.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="mb-1 flex items-center justify-between text-[11px] font-medium uppercase tracking-wide text-[#9397A0]">
                <span>Magnitude</span>
                <span className="font-mono normal-case tabular-nums text-[#0A0B0D]">×{magnitude}</span>
              </label>
              <input
                type="range"
                min={1}
                max={5}
                step={0.5}
                value={magnitude}
                onChange={(e) => setMagnitude(Number(e.target.value))}
                className="w-full accent-[#0052FF]"
              />
            </div>

            <div>
              <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-[#9397A0]">
                Event time
              </label>
              <input type="time" value={time} onChange={(e) => setTime(e.target.value)} className={fieldClass} />
            </div>

            <div className="flex flex-wrap gap-1.5">
              {SCENARIO_PRESETS.map((p) => (
                <PillButton
                  key={p.id}
                  size="sm"
                  variant="secondary"
                  onClick={() => {
                    setCorridor(p.corridor_id)
                    setMagnitude(p.magnitude)
                    setTime(p.time)
                  }}
                >
                  {p.label}
                </PillButton>
              ))}
            </div>

            <PillButton className="w-full" size="sm" onClick={() => injectMut.mutate()} disabled={injectMut.isPending}>
              {injectMut.isPending ? 'Injecting…' : 'Inject & re-solve'}
            </PillButton>
          </Panel>

          <Panel title="Outcome (analytical)" bodyClassName="p-3">
            <div className="grid grid-cols-2 gap-2">
              <MetricCompare
                label="Coverage"
                unit="%"
                bau={bau?.coverage ?? undefined}
                prahari={coveragePrahar ?? undefined}
              />
              <MetricCompare
                label="Response"
                unit="min"
                bau={bau?.exp_resp ?? undefined}
                prahari={respPrahar ?? undefined}
              />
            </div>
          </Panel>

          <div className="flex gap-2">
            <PillButton
              variant="outline"
              size="sm"
              className="flex-1"
              onClick={() => {
                const id = `sc-${Date.now()}`
                save({
                  id,
                  name: `${corridorName(corridors, corridor)} ×${magnitude}`,
                  corridor_id: corridor,
                  magnitude,
                  time,
                  coverage_pct: simResult?.coverage ?? injectResult?.coverage_pct ?? 0,
                  exp_resp_min: simResult?.exp_resp ?? injectResult?.exp_resp_min ?? 0,
                })
                setActive(id)
                toast.success('Scenario saved')
              }}
            >
              Save scenario
            </PillButton>
          </div>

          {scenarios.length > 0 && (
            <Panel
              title="Saved scenarios"
              meta={<span className="text-[10px] tabular-nums text-[#9397A0]">{scenarios.length}</span>}
              bodyClassName="p-1"
            >
              {scenarios.map((s) => (
                <button
                  key={s.id}
                  type="button"
                  onClick={() => setCompare(s.id)}
                  className={cn(
                    'flex w-full items-center justify-between rounded-md px-2.5 py-2 text-left text-xs transition-colors hover:bg-[#F9FAFB]',
                    compareId === s.id && 'bg-[#EBF1FF] font-medium text-[#0052FF]',
                    activeId === s.id && compareId !== s.id && 'text-[#0A0B0D]',
                    activeId !== s.id && compareId !== s.id && 'text-[#5B616E]',
                  )}
                >
                  <span className="truncate">{s.name}</span>
                  {activeId === s.id && <span className="ml-2 shrink-0 text-[10px] text-[#9397A0]">active</span>}
                </button>
              ))}
            </Panel>
          )}

          {(active || compare) && (
            <p className="px-1 text-[10px] text-[#9397A0]">
              {active && <>Active: {active.name}</>}
              {active && compare && ' · '}
              {compare && <>Compare: {compare.name}</>}
            </p>
          )}
        </div>
      </div>
    </PageScaffold>
  )
}

function MetricCompare({
  label,
  unit,
  bau,
  prahari,
}: {
  label: string
  unit: string
  bau?: number
  prahari?: number
}) {
  return (
    <div className="rounded-lg border border-[#EEF0F3] bg-[#F9FAFB] p-2.5">
      <p className="text-[10px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className="mt-1 font-mono text-lg font-bold tabular-nums text-[#098551]">
        {prahari != null ? prahari.toFixed(1) : '—'}
        <span className="ml-0.5 text-xs font-medium text-[#5B616E]">{unit}</span>
      </p>
      <p className="mt-0.5 text-[10px] text-[#9397A0]">
        BAU {bau != null ? `${bau.toFixed(1)}${unit === '%' ? '%' : ` ${unit}`}` : '—'}
      </p>
    </div>
  )
}