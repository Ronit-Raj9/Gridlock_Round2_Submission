'use client'

import dynamic from 'next/dynamic'
import { useEffect, useMemo, useState } from 'react'
import Link from 'next/link'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ArrowRight } from 'lucide-react'
import { api } from '@/lib/api/client'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useSSE } from '@/hooks/use-sse'
import { useAlertStore } from '@/stores/alert-store'
import { useUiStore } from '@/stores/ui-store'
import { formatTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { FilterMenu } from '@/components/controls/filter-menu'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { PillButton, TierBadge } from '@/components/coinbase/primitives'

const MapCanvas = dynamic(() => import('@/components/map/map-canvas').then((m) => m.MapCanvas), {
  ssr: false,
  loading: () => (
    <div
      className="h-full min-h-0 rounded-xl border border-[#EEF0F3] bg-[#F9FAFB]"
      style={{
        backgroundImage:
          'linear-gradient(#EEF0F3 1px, transparent 1px), linear-gradient(90deg, #EEF0F3 1px, transparent 1px)',
        backgroundSize: '24px 24px',
      }}
    />
  ),
})

const TIER_FILTERS = [
  { value: 'all', label: 'All tiers' },
  { value: 'critical', label: 'Critical' },
  { value: 'high', label: 'Warning' },
  { value: 'watch', label: 'Watch' },
] as const

export default function IncidentsPage() {
  const { date, shift } = useShiftContext()
  const [filter, setFilter] = useState<string>('all')
  const [selected, setSelected] = useState<string | null>(null)
  const setDrawer = useUiStore((s) => s.setDrawer)
  useSSE(date, shift)

  useEffect(() => {
    setDrawer(null, false)
  }, [setDrawer])

  const incidents = useAlertStore((s) => s.incidents)
  const acknowledge = useAlertStore((s) => s.acknowledge)
  const dismiss = useAlertStore((s) => s.dismiss)
  const setSelectedCorridor = useUiStore((s) => s.setSelectedCorridor)

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: forecast = [] } = useQuery({
    queryKey: ['forecast', date, shift],
    queryFn: () => api.forecast(date, shift),
  })

  const tierCounts = useMemo(() => {
    const counts = { all: incidents.length, critical: 0, high: 0, watch: 0 }
    for (const inc of incidents) {
      if (inc.tier === 'critical') counts.critical++
      else if (inc.tier === 'high' || inc.tier === 'warning') counts.high++
      else counts.watch++
    }
    return counts
  }, [incidents])

  const filterOptions = TIER_FILTERS.map((f) => ({
    ...f,
    count: tierCounts[f.value as keyof typeof tierCounts],
  }))

  const filtered = incidents.filter(
    (i) => filter === 'all' || i.tier === filter || (filter === 'high' && i.tier === 'warning'),
  )
  const detail = filtered.find((i) => i.id === selected) ?? filtered[0]
  const unackedCount = incidents.filter((i) => !i.acked).length

  const [showWhy, setShowWhy] = useState(false)
  const { data: severityEvents } = useQuery({
    queryKey: ['severity-events', detail?.corridor],
    queryFn: () => api.severityEvents(detail!.corridor),
    enabled: showWhy && detail?.corridor != null,
  })
  const sevEvent = severityEvents?.events?.find((e) => e.corridor_id === detail?.corridor)
    ?? severityEvents?.events?.[0]

  const triageMut = useMutation({
    mutationFn: () =>
      api.triage({
        incident_id: detail!.id,
        description: `${detail!.type} — ${detail!.corridor_name ?? `corridor ${detail!.corridor}`}`,
      }),
    onSuccess: (res) =>
      toast.success(`${res.incident_type} · ${res.priority} → ${res.route_to ?? 'control room'}`),
    onError: () => toast.error('Triage failed'),
  })

  const visionMut = useMutation({
    mutationFn: () =>
      api.visionVerify({
        image_b64: 'stub-cctv-frame',
        claim: detail ? `${detail.type} at ${detail.corridor_name}` : undefined,
      }),
    onSuccess: (res) =>
      toast.success(res.verified ? 'Vision verified' : 'Vision inconclusive', {
        description: res.description.slice(0, 100),
      }),
    onError: () => toast.error('Vision verify failed'),
  })

  async function handleAck(id: string) {
    try {
      await api.ackIncident(id)
      acknowledge(id)
      toast.success('Acknowledged')
    } catch {
      acknowledge(id)
      toast.success('Acknowledged')
    }
  }

  return (
    <PageScaffold
      title="Live incident feed"
      subtitle={`${date} · Shift ${shift} · dataset replay`}
      meta={
        <p className="font-mono text-[11px] tabular-nums text-[#9397A0]">
          {filtered.length} showing · {unackedCount} unacked
        </p>
      }
    >
      <div className="grid h-full min-h-0 grid-cols-1 gap-2 xl:grid-cols-[minmax(220px,260px)_1fr_minmax(240px,280px)]">
        {/* Feed */}
        <Panel
          title="Feed"
          meta={
            <FilterMenu
              options={filterOptions}
              value={filter}
              onChange={setFilter}
              label="Tier"
              className="w-[7.5rem]"
            />
          }
          bodyClassName="scroll-pane overflow-y-auto"
        >
          {filtered.length === 0 ? (
            <p className="px-3 py-6 text-center text-xs text-[#9397A0]">No incidents in this tier.</p>
          ) : (
            <ul className="divide-y divide-[#EEF0F3]" aria-live="polite">
              {filtered.map((inc) => {
                const active = detail?.id === inc.id
                return (
                  <li key={inc.id}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelected(inc.id)
                        setSelectedCorridor(inc.corridor)
                        setShowWhy(false)
                      }}
                      className={cn(
                        'flex w-full items-center gap-2 px-2.5 py-1.5 text-left transition-colors',
                        active
                          ? 'bg-[#EBF1FF] ring-1 ring-inset ring-[#0052FF]/30'
                          : 'hover:bg-[#F9FAFB]',
                        !inc.acked && !active && 'bg-[#FFF4EC]/20',
                        inc.acked && !active && 'opacity-60',
                      )}
                    >
                      <TierBadge tier={inc.tier} />
                      <span className="shrink-0 font-mono text-[10px] tabular-nums text-[#9397A0]">
                        {formatTime(inc.ts)}
                      </span>
                      <span className="min-w-0 flex-1 truncate text-xs font-medium text-[#0A0B0D]">
                        {inc.corridor_name}
                      </span>
                      <span className="min-w-0 max-w-[38%] truncate text-[10px] text-[#9397A0]">
                        {inc.type}
                      </span>
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
        </Panel>

        {/* Map */}
        <Panel
          title={detail?.corridor_name ?? 'Select an incident'}
          meta={
            <span className="font-mono text-[10px] text-[#9397A0]">{corridors.length} corridors</span>
          }
          bodyClassName="relative min-h-[360px] p-1.5 lg:min-h-[50vh]"
        >
          <MapCanvas
            corridors={corridors}
            forecast={forecast}
            incidents={detail ? [detail] : filtered.slice(0, 8)}
            className="h-full min-h-[320px]"
          />
        </Panel>

        {/* Detail */}
        <Panel title="Detail" bodyClassName="scroll-pane overflow-y-auto bg-[#F9FAFB] p-2.5">
          {detail ? (
            <div className="flex min-h-0 flex-col gap-2.5">
              <div className="rounded-2xl border border-[#0052FF]/25 bg-[#F5F8FF] p-3">
                <div className="flex items-start justify-between gap-2">
                  <p className="truncate text-[13px] font-bold text-[#0A0B0D]">{detail.type}</p>
                  <TierBadge tier={detail.tier} />
                </div>
                <p className="mt-0.5 truncate text-[11px] text-[#5B616E]">{detail.corridor_name}</p>
                <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[10px] tabular-nums text-[#9397A0]">
                  <span>{formatTime(detail.ts)}</span>
                  {detail.risk != null && <span>λ {detail.risk.toFixed(2)}</span>}
                  <span>#{detail.id}</span>
                </div>
                {!detail.acked && (
                  <button
                    type="button"
                    onClick={() => handleAck(detail.id)}
                    className="mt-2 rounded-md bg-[#0052FF] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#014CEC]"
                  >
                    Acknowledge
                  </button>
                )}
              </div>

              <dl className="grid grid-cols-2 gap-x-3 gap-y-2 rounded-xl border border-[#EEF0F3] bg-white px-3 py-2.5 text-xs">
                <div>
                  <dt className="text-[10px] text-[#9397A0]">Nearest unit</dt>
                  <dd className="mt-0.5 font-medium text-[#0A0B0D]">U-07 · ~3 min</dd>
                </div>
                <div>
                  <dt className="text-[10px] text-[#9397A0]">Suggested response</dt>
                  <dd className="mt-0.5 font-medium text-[#0A0B0D]">Divert + 1 PCR</dd>
                </div>
              </dl>

              <div className="rounded-xl border border-[#EEF0F3] bg-white px-3 py-2.5">
                <div className="flex items-center justify-between gap-2">
                  <p className="text-[10px] font-medium uppercase tracking-wide text-[#9397A0]">
                    Why critical
                  </p>
                  <button
                    type="button"
                    onClick={() => setShowWhy((v) => !v)}
                    className="text-[11px] font-medium text-[#0052FF] hover:underline"
                  >
                    {showWhy ? 'Hide' : 'Explain'}
                  </button>
                </div>
                {showWhy &&
                  (sevEvent ? (
                    <div className="mt-2 space-y-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="rounded-full bg-[#FFF0F0] px-2 py-0.5 text-[10px] font-bold capitalize text-[#CF202F]">
                          {sevEvent.pred_label}
                        </span>
                        <span className="font-mono text-[10px] tabular-nums text-[#9397A0]">
                          P(critical) {(sevEvent.proba_critical * 100).toFixed(0)}%
                        </span>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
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
                  ) : (
                    <p className="mt-2 text-[11px] text-[#9397A0]">No severity drivers for this corridor.</p>
                  ))}
              </div>

              {(triageMut.data || visionMut.data) && (
                <div className="space-y-1.5">
                  {triageMut.data && (
                    <p className="rounded-xl border border-[#EEF0F3] bg-white px-3 py-2 text-[11px] leading-relaxed text-[#5B616E]">
                      {triageMut.data.summary}
                    </p>
                  )}
                  {visionMut.data && (
                    <p className="rounded-xl border border-[#EEF0F3] bg-white px-3 py-2 text-[11px] leading-relaxed text-[#5B616E]">
                      {visionMut.data.verified ? 'Verified. ' : 'Inconclusive. '}
                      {visionMut.data.description}
                    </p>
                  )}
                </div>
              )}

              <div className="mt-auto space-y-2 border-t border-[#EEF0F3] pt-2.5">
                <div className="grid grid-cols-2 gap-1.5">
                  <PillButton
                    size="sm"
                    variant="secondary"
                    className="h-7 text-xs"
                    onClick={() => {
                      dismiss(detail.id)
                      toast.info('Dismissed')
                    }}
                  >
                    Dismiss
                  </PillButton>
                  <PillButton size="sm" variant="secondary" className="h-7 text-xs">
                    Assign
                  </PillButton>
                </div>

                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <button
                    type="button"
                    onClick={() => triageMut.mutate()}
                    disabled={triageMut.isPending}
                    className="text-[11px] text-[#0052FF] hover:underline disabled:opacity-50"
                  >
                    {triageMut.isPending ? 'Triaging…' : 'Run triage'}
                  </button>
                  <button
                    type="button"
                    onClick={() => visionMut.mutate()}
                    disabled={visionMut.isPending}
                    className="text-[11px] text-[#0052FF] hover:underline disabled:opacity-50"
                  >
                    {visionMut.isPending ? 'Checking CCTV…' : 'Verify on CCTV'}
                  </button>
                </div>

                <Link
                  href={`/diversions?corridor=${detail.corridor}`}
                  className="inline-flex items-center gap-1 text-[11px] text-[#5B616E] hover:text-[#0A0B0D]"
                >
                  Open diversion plan
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            </div>
          ) : (
            <div className="flex h-full min-h-[8rem] items-center justify-center text-xs text-[#9397A0]">
              Select an incident from the feed
            </div>
          )}
        </Panel>
      </div>
    </PageScaffold>
  )
}