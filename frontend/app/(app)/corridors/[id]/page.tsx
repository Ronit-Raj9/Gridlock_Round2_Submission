'use client'

import dynamic from 'next/dynamic'
import Link from 'next/link'
import { use } from 'react'
import { useQuery } from '@tanstack/react-query'
import { ArrowLeft } from 'lucide-react'
import { api } from '@/lib/api/client'
import { bandDataFromCurve } from '@/lib/sparklines'
import { formatTime } from '@/lib/format'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useUiStore } from '@/stores/ui-store'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { PillButton, RiskBadge, TierBadge } from '@/components/coinbase/primitives'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { cn } from '@/lib/utils'

const MapCanvas = dynamic(() => import('@/components/map/map-canvas').then((m) => m.MapCanvas), {
  ssr: false,
  loading: () => (
    <div
      className="absolute inset-2 min-h-[260px] rounded-xl border border-[#EEF0F3] bg-[#F9FAFB]"
      style={{
        backgroundImage:
          'linear-gradient(#EEF0F3 1px, transparent 1px), linear-gradient(90deg, #EEF0F3 1px, transparent 1px)',
        backgroundSize: '24px 24px',
      }}
    />
  ),
})

function MetricTile({
  label,
  value,
  hint,
  accent,
}: {
  label: string
  value: string
  hint?: string
  accent?: string
}) {
  return (
    <div className="flex min-w-0 flex-col justify-center rounded-xl border border-[#EEF0F3] bg-[#F9FAFB] px-2.5 py-2">
      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className={cn('mt-0.5 text-base font-bold tabular-nums leading-none text-[#0A0B0D]', accent)}>{value}</p>
      {hint && <p className="mt-1 text-[10px] text-[#9397A0]">{hint}</p>}
    </div>
  )
}

export default function CorridorPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params)
  const corridorId = Number(id)
  const { date, shift } = useShiftContext()
  const setSelectedCorridor = useUiStore((s) => s.setSelectedCorridor)

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })

  const { data: detail, isLoading } = useQuery({
    queryKey: ['corridor-detail', corridorId, date, shift],
    queryFn: () => api.corridorDetail(corridorId, date, shift),
  })

  const { data: forecast = [] } = useQuery({
    queryKey: ['forecast', date, shift],
    queryFn: () => api.forecast(date, shift),
  })

  const { data: clearance } = useQuery({
    queryKey: ['clearance', corridorId, date, shift],
    queryFn: () => api.clearance(corridorId, date, shift),
  })

  const { data: severityEvents } = useQuery({
    queryKey: ['severity-events', corridorId],
    queryFn: () => api.severityEvents(corridorId),
  })

  const corridor = corridors.find((c) => c.id === corridorId)
  const row = forecast.find((f) => f.corridor_id === corridorId)
  const lambdaUpper = detail?.lambda_upper ?? row?.lambda_upper ?? 0
  const lambdaPoint = detail?.lambda_point ?? row?.lambda_point ?? 0
  const confidence = row?.conf ?? 0.9
  const band = bandDataFromCurve(detail?.forecast_curve)
  const incidents = detail?.recent_incidents ?? []
  const sevEvent =
    severityEvents?.events?.find((e) => e.corridor_id === corridorId) ?? severityEvents?.events?.[0]

  if (isLoading) {
    return (
      <PageScaffold title="Corridor" subtitle="Loading…" fill={false}>
        <div className="space-y-2">
          <div className="h-8 w-48 animate-pulse rounded-lg bg-[#EEF0F3]" />
          <div className="h-64 animate-pulse rounded-xl bg-[#EEF0F3]" />
        </div>
      </PageScaffold>
    )
  }

  if (!corridor) {
    return (
      <PageScaffold title="Corridor" subtitle="Not found" fill={false}>
        <div className="rounded-xl border border-[#EEF0F3] bg-white p-6 text-center">
          <p className="text-sm text-[#9397A0]">Corridor not found</p>
          <Link href="/forecast" className="mt-4 inline-block">
            <PillButton variant="outline" size="sm">
              Back to Risk Explorer
            </PillButton>
          </Link>
        </div>
      </PageScaffold>
    )
  }

  return (
    <PageScaffold
      title={corridor.name}
      subtitle={`${corridor.zone ?? 'Bengaluru'} · Corridor ${corridorId}`}
      meta={
        <span className="font-mono text-[11px] tabular-nums text-[#9397A0]">
          {date} · Shift {shift}
        </span>
      }
      actions={
        <Link href="/forecast">
          <PillButton variant="ghost" size="sm" className="gap-1.5 text-[#5B616E]">
            <ArrowLeft className="h-3.5 w-3.5" />
            Risk Explorer
          </PillButton>
        </Link>
      }
    >
      <div className="grid h-full min-h-0 grid-cols-1 gap-2.5 lg:grid-cols-2">
        <Panel title="Corridor map" className="min-h-[320px] lg:min-h-0">
          <div className="relative h-full min-h-[320px] p-2">
            <MapCanvas
              corridors={[corridor]}
              forecast={forecast}
              date={date}
              shift={shift}
              focusCorridorId={corridorId}
              onCorridorClick={(id) => setSelectedCorridor(id)}
              className="absolute inset-2 h-[calc(100%-1rem)] min-h-[280px]"
            />
          </div>
        </Panel>

        <div className="flex min-h-0 flex-col gap-2.5">
          <Panel title="Risk snapshot" bodyClassName="p-3">
            <div className="flex flex-wrap items-center gap-2">
              <RiskBadge lambda={lambdaUpper} />
              <span className="text-xl font-bold tabular-nums text-[#0A0B0D]">λ {lambdaUpper.toFixed(2)}</span>
              <span className="text-[11px] text-[#9397A0]">upper bound</span>
            </div>

            <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
              <MetricTile label="λ point" value={lambdaPoint.toFixed(2)} />
              <MetricTile
                label="Confidence"
                value={confidence.toFixed(2)}
                hint={row?.basis ? row.basis : undefined}
              />
              <MetricTile
                label="Clearance"
                value={clearance ? `${clearance.predicted_clearance_min.toFixed(0)} min` : '—'}
                hint={clearance?.cause_group ?? undefined}
              />
              <MetricTile label="Incidents" value={String(incidents.length)} hint="recent shift" />
            </div>

            {detail?.drivers?.length ? (
              <p className="mt-3 text-[11px] leading-relaxed text-[#5B616E]">
                <span className="font-medium text-[#0A0B0D]">Drivers:</span> {detail.drivers.join(' · ')}
              </p>
            ) : null}

            {sevEvent && (
              <div className="mt-3 border-t border-[#EEF0F3] pt-2.5">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-medium text-[#0A0B0D]">Severity drivers</span>
                  <span className="rounded-full bg-[#FFF0F0] px-2 py-0.5 text-[10px] font-bold capitalize text-[#CF202F]">
                    {sevEvent.pred_label}
                  </span>
                  <span className="font-mono text-[10px] tabular-nums text-[#9397A0]">
                    P(critical) {(sevEvent.proba_critical * 100).toFixed(0)}%
                  </span>
                </div>
                <div className="mt-1.5 flex flex-wrap gap-1.5">
                  {sevEvent.top_drivers.map((d) => (
                    <span
                      key={d}
                      className="rounded-full bg-[#EBF1FF] px-2 py-0.5 text-[10px] font-medium text-[#0052FF]"
                    >
                      {d}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {clearance && (
              <p className="mt-3 border-t border-[#EEF0F3] pt-2.5 text-[11px] leading-relaxed text-[#5B616E]">
                <span className="font-medium text-[#0A0B0D]">Expected clearance:</span>{' '}
                <span className="font-mono tabular-nums text-[#0A0B0D]">
                  {clearance.predicted_clearance_min.toFixed(0)} min
                </span>
                {clearance.cause_group ? ` · ${clearance.cause_group}` : ''}
                {clearance.proposal ? ' · proposal (no historical match)' : ''}
                {clearance.basis ? (
                  <span className="block text-[10px] text-[#9397A0]">{clearance.basis}</span>
                ) : null}
              </p>
            )}
          </Panel>

          <Panel title="Forecast band" bodyClassName="px-3 pb-3">
            <div className="h-40 lg:h-44">
              {band.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
                  <AreaChart data={band}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EEF0F3" />
                    <XAxis dataKey="hour" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} width={28} />
                    <Tooltip />
                    <Area type="monotone" dataKey="upper" stroke="#CF202F" fill="#CF202F22" name="λ upper" />
                    <Area type="monotone" dataKey="point" stroke="#0052FF" fill="#0052FF22" name="λ point" />
                  </AreaChart>
                </ResponsiveContainer>
              ) : detail?.history?.length ? (
                <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
                  <AreaChart data={detail.history.map((v, i) => ({ i, v }))}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EEF0F3" />
                    <XAxis dataKey="i" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} width={28} />
                    <Area type="monotone" dataKey="v" stroke="#0052FF" fill="#0052FF22" name="history" />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <p className="flex h-full items-center justify-center text-xs text-[#9397A0]">
                  No forecast curve for this corridor
                </p>
              )}
            </div>
          </Panel>

          <Panel
            title="Recent incidents"
            className="min-h-0 flex-1"
            meta={
              <span className="text-[10px] tabular-nums text-[#9397A0]">
                {incidents.length} total
              </span>
            }
            bodyClassName="scroll-pane min-h-0 flex-1 overflow-y-auto p-0"
          >
            {incidents.length > 0 ? (
              <ul className="divide-y divide-[#EEF0F3]">
                {incidents.map((inc) => (
                  <li key={inc.id} className="flex items-start gap-2.5 px-3 py-2.5">
                    <TierBadge tier={inc.tier} />
                    <div className="min-w-0 flex-1">
                      <p className="text-[11px] font-medium text-[#0A0B0D]">{inc.type}</p>
                      <p className="mt-0.5 text-[10px] text-[#9397A0]">
                        {inc.corridor_name ?? `C${inc.corridor}`} · {formatTime(inc.ts)}
                      </p>
                    </div>
                    {inc.risk != null && (
                      <span className="shrink-0 font-mono text-[10px] tabular-nums text-[#5B616E]">
                        {inc.risk.toFixed(1)}
                      </span>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="px-3 py-8 text-center text-xs text-[#9397A0]">No recent incidents for this shift</p>
            )}
          </Panel>
        </div>
      </div>
    </PageScaffold>
  )
}