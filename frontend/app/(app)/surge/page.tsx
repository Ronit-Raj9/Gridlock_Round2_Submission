'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { TrendingUp } from 'lucide-react'
import { api } from '@/lib/api/client'
import { useShiftContext } from '@/hooks/use-shift-context'
import { PillButton, TierBadge } from '@/components/coinbase/primitives'
import { PageScaffold } from '@/components/layout/page-scaffold'

export default function SurgePage() {
  const { date, shift } = useShiftContext()

  const { data, isLoading, refetch } = useQuery({
    queryKey: ['surge', date, shift],
    queryFn: () => api.surge(date, shift),
    refetchInterval: 120_000,
  })

  const warnings = data?.warnings ?? []

  return (
    <PageScaffold
      className="max-w-none"
      title="Crowd Surge Early Warning"
      subtitle="F28 — fuse event metadata + forecast signals days ahead"
      meta={
        data ? (
          <span className="hidden font-mono text-[11px] tabular-nums text-[#9397A0] sm:inline">
            {data.mode} · {data.proposal ? 'proposal' : 'live'}
          </span>
        ) : null
      }
      actions={
        <PillButton
          size="sm"
          variant="secondary"
          className="h-7 shrink-0 px-3 text-xs"
          onClick={() => refetch()}
          disabled={isLoading}
        >
          {isLoading ? '…' : 'Refresh'}
        </PillButton>
      }
    >
      <div className="flex min-h-0 flex-1 flex-col">
        {isLoading && (
          <div className="flex flex-1 items-center justify-center rounded-xl border border-[#EEF0F3] bg-white px-4 py-8 text-sm text-[#9397A0]">
            Loading surge warnings…
          </div>
        )}

        {!isLoading && warnings.length === 0 && (
          <div className="flex flex-1 items-center justify-center rounded-xl border border-[#EEF0F3] bg-white px-4 py-8 text-sm text-[#9397A0]">
            No surge warnings for this shift.
          </div>
        )}

        {!isLoading && warnings.length > 0 && (
          <div className="scroll-pane min-h-0 flex-1 space-y-2">
            {warnings.map((w) => (
              <article
                key={w.id}
                className="rounded-xl border border-[#EEF0F3] bg-white px-3 py-2.5 shadow-[0_1px_2px_rgba(10,11,13,0.04)]"
              >
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <TierBadge tier={w.tier} />
                  <h3 className="min-w-0 flex-1 truncate text-sm font-semibold text-[#0A0B0D]">
                    {w.event_name}
                  </h3>
                  <span className="shrink-0 font-mono text-xs font-semibold tabular-nums text-[#ED702F]">
                    {(w.risk_score * 100).toFixed(0)}%
                  </span>
                  <Link
                    href="/bandobast"
                    className="shrink-0 text-xs font-medium text-[#0052FF] hover:underline"
                  >
                    Bandobast →
                  </Link>
                </div>

                <p className="mt-0.5 truncate text-[11px] text-[#5B616E]">
                  {w.venue_name} · {w.expected_crowd.toLocaleString()} expected
                </p>

                <div className="mt-2 flex flex-wrap items-start gap-x-5 gap-y-2">
                  {w.signals.map((s) => (
                    <div key={s.source} className="min-w-0">
                      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">
                        {s.source}
                      </p>
                      <p className="text-base font-bold tabular-nums text-[#0A0B0D]">
                        {s.value.toLocaleString()}
                        {s.unit ? (
                          <span className="ml-1 text-xs font-normal text-[#9397A0]">{s.unit}</span>
                        ) : null}
                      </p>
                      <p className="flex items-center gap-0.5 text-[10px] font-semibold text-[#ED702F]">
                        <TrendingUp className="h-3 w-3 shrink-0" />
                        +{s.delta_pct}% vs baseline
                      </p>
                    </div>
                  ))}
                </div>

                <p className="mt-2 line-clamp-1 text-[11px] text-[#9397A0]">{w.recommendation}</p>
              </article>
            ))}
          </div>
        )}

        {data && (
          <p className="mt-2 shrink-0 text-[11px] text-[#9397A0] sm:hidden">
            {date} · Shift {shift} · {data.mode} · {data.proposal ? 'proposal' : 'live'}
          </p>
        )}
      </div>
    </PageScaffold>
  )
}