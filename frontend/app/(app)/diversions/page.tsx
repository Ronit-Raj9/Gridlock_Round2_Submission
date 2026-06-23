'use client'

import dynamic from 'next/dynamic'
import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { normalizeDiversion } from '@/lib/diversion'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useDeploymentStore } from '@/stores/deployment-store'
import { PillButton } from '@/components/coinbase/primitives'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { useMapStore } from '@/stores/map-store'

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

const selectClass =
  'h-8 w-full rounded-lg border border-[#EEF0F3] bg-[#F9FAFB] px-2.5 text-sm font-medium text-[#0A0B0D] transition-colors hover:border-[#DCDFE4] focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]'

type BarricadeSpec = {
  basis?: string
  zones?: string[]
  devices?: Record<string, number>
  priority?: number
}

export default function DiversionsPage() {
  const { date, shift } = useShiftContext()
  const p = useDeploymentStore((s) => s.p)
  const tau = useDeploymentStore((s) => s.tau)
  const robust = useDeploymentStore((s) => s.robust)
  const [closed, setClosed] = useState(10)
  const toggleLayer = useMapStore((s) => s.toggleLayer)

  useEffect(() => {
    toggleLayer('diversions')
    return () => toggleLayer('diversions')
  }, [toggleLayer])

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: forecast = [] } = useQuery({ queryKey: ['forecast', date, shift], queryFn: () => api.forecast(date, shift) })
  const { data: diversion } = useQuery({
    queryKey: ['divert', closed],
    queryFn: () => api.divert(closed),
  })

  const { data: closeResult, refetch: refetchClose } = useQuery({
    queryKey: ['close-corridor', date, shift, closed, p],
    queryFn: () => api.closeCorridor({ date, shift, closed_corridor: closed, p, tau, robust }),
    enabled: false,
  })

  const advisoryMut = useMutation({
    mutationFn: () => api.draftAdvisory(closed, { date, shift }),
    onSuccess: (data) => toast.success('Advisory draft ready', { description: data.text.slice(0, 80) + '…' }),
    onError: () => toast.error('Advisory draft failed'),
  })

  const activeDiversion = normalizeDiversion(
    closeResult?.diversion ?? diversion ?? null,
    closed,
  )
  const barricade = (activeDiversion?.barricade ?? {}) as BarricadeSpec
  const zones = barricade.zones ?? []
  const devices = barricade.devices ?? {}
  const closedName = corridors.find((c) => c.id === closed)?.name ?? `Corridor ${closed}`

  return (
    <PageScaffold
      title="Diversion & Barricade Planner"
      subtitle="IRC SP:55 barricade plan + signal preemption"
      meta={
        <p className="shrink-0 font-mono text-[11px] tabular-nums text-[#9397A0]">
          {date} · Shift {shift}
        </p>
      }
    >
      <div className="flex h-full min-h-0 gap-2 lg:gap-2.5">
        <div className="relative min-h-[360px] flex-1 overflow-hidden rounded-xl border border-[#EEF0F3] bg-[#F9FAFB] lg:min-h-[50vh]">
          <MapCanvas
            corridors={corridors}
            forecast={forecast}
            diversion={activeDiversion}
            className="absolute inset-0 h-full"
          />
        </div>

        <aside className="flex w-[320px] shrink-0 flex-col gap-2 overflow-y-auto lg:gap-2.5">
          <Panel title="Close corridor">
            <div className="flex flex-col gap-2.5 p-3">
              <div>
                <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">Corridor</p>
                <select
                  value={closed}
                  onChange={(e) => setClosed(Number(e.target.value))}
                  className={`mt-1 ${selectClass}`}
                  aria-label="Close corridor"
                >
                  {corridors.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>

              {closeResult ? (
                <p className="text-[11px] leading-relaxed text-[#5B616E]">
                  KPI delta: coverage {closeResult.coverage_delta >= 0 ? '+' : ''}
                  {closeResult.coverage_delta.toFixed(1)}% · response +{closeResult.resp_delta.toFixed(1)} min
                </p>
              ) : (
                <p className="text-[11px] leading-relaxed text-[#5B616E]">
                  Primary detour via {activeDiversion?.primary?.length ?? 0} corridors (IRC SP:55) ·{' '}
                  <span className="font-medium text-[#0A0B0D]">{closedName}</span>
                </p>
              )}

              <PillButton
                variant="secondary"
                size="sm"
                className="h-8 w-full text-xs"
                onClick={async () => {
                  const { data } = await refetchClose()
                  if (data) toast.success('Close-corridor re-solve complete')
                }}
              >
                Close corridor & preview KPIs
              </PillButton>
            </div>
          </Panel>

          <Panel
            title="Barricades (IRC SP:55)"
            meta={
              <span className="text-[10px] tabular-nums text-[#9397A0]">
                {barricade.basis ?? 'IRC SP:55'} · P{barricade.priority ?? '—'}
              </span>
            }
            className="min-h-0 flex-1"
            bodyClassName="overflow-y-auto"
          >
            <div className="flex flex-col">
              <p className="border-b border-[#EEF0F3] px-3 py-1.5 text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">
                Zones
              </p>
              {zones.length > 0 ? (
                zones.map((z) => (
                  <div
                    key={z}
                    className="flex items-center border-b border-[#F9FAFB] px-3 py-2 text-sm capitalize text-[#0A0B0D]"
                  >
                    {z.replace(/_/g, ' ')}
                  </div>
                ))
              ) : (
                <p className="border-b border-[#F9FAFB] px-3 py-2 text-[11px] text-[#9397A0]">No zones defined</p>
              )}

              <p className="border-b border-[#EEF0F3] px-3 py-1.5 text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">
                Devices
              </p>
              {Object.keys(devices).length > 0 ? (
                Object.entries(devices).map(([key, qty]) => (
                  <div
                    key={key}
                    className="flex items-center justify-between gap-2 border-b border-[#F9FAFB] px-3 py-2 text-sm"
                  >
                    <span className="capitalize text-[#0A0B0D]">{key.replace(/_/g, ' ')}</span>
                    <span className="shrink-0 font-medium tabular-nums text-[#0A0B0D]">{qty}</span>
                  </div>
                ))
              ) : (
                <p className="border-b border-[#F9FAFB] px-3 py-2 text-[11px] text-[#9397A0]">No devices listed</p>
              )}

              <p className="px-3 py-2.5 text-[11px] text-[#5B616E]">
                Signal preempt:{' '}
                <span className="font-medium tabular-nums text-[#0A0B0D]">
                  {activeDiversion?.preempt?.length ?? 0}
                </span>{' '}
                junctions → green corridor
              </p>
            </div>
          </Panel>

          <div className="flex shrink-0 flex-col gap-1.5">
            <PillButton
              variant="outline"
              size="sm"
              className="h-8 w-full text-xs"
              onClick={() => advisoryMut.mutate()}
              disabled={advisoryMut.isPending}
            >
              Draft public advisory
            </PillButton>
            <PillButton variant="outline" size="sm" className="h-8 w-full text-xs">
              Export barricade order — PDF
            </PillButton>
          </div>
        </aside>
      </div>
    </PageScaffold>
  )
}