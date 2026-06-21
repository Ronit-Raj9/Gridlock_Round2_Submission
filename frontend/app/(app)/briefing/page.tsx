'use client'

import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { SHIFTS } from '@/config/constants'
import { formatDate } from '@/lib/format'
import { useShiftContext } from '@/hooks/use-shift-context'
import { PillButton } from '@/components/coinbase/primitives'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'

export default function BriefingPage() {
  const { date, shift } = useShiftContext()
  const { data: briefing } = useQuery({
    queryKey: ['briefing', date, shift],
    queryFn: () => api.briefing(date, shift),
  })

  const orders = briefing?.orders ?? []

  return (
    <PageScaffold
      title={`Briefing — ${formatDate(date)} · ${SHIFTS[shift].label}`}
      subtitle="GenAI shift orders — human-in-loop approve"
      meta={
        <span
          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${
            briefing?.grounded
              ? 'bg-[#E6F4ED] text-[#098551]'
              : 'bg-[#F9FAFB] text-[#9397A0] border border-[#EEF0F3]'
          }`}
        >
          {briefing?.grounded ? '✓ Verified' : 'Template'}
        </span>
      }
      fill={false}
      className="max-w-3xl mx-auto w-full"
    >
      <div className="flex flex-col gap-2 lg:gap-2.5">
        <Panel
          title="Summary"
          meta={
            <span className="text-[10px] tabular-nums text-[#9397A0]">
              {briefing?.mode ?? 'template'}
            </span>
          }
        >
          <p className="px-3 py-2.5 text-[13px] leading-relaxed text-[#5B616E]">
            {briefing?.summary_text ?? 'Loading briefing…'}
          </p>
        </Panel>

        <Panel
          title="Orders"
          meta={
            <span className="rounded-full bg-[#EBF1FF] px-2 py-0.5 text-[10px] font-semibold tabular-nums text-[#0052FF]">
              {orders.length}
            </span>
          }
        >
          <ul className="divide-y divide-[#EEF0F3]">
            {orders.length === 0 && (
              <li className="px-3 py-4 text-center text-[11px] text-[#9397A0]">No orders yet</li>
            )}
            {orders.map((o, i) => (
              <li key={i} className="flex items-start gap-2.5 px-3 py-2.5">
                <span className="mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-[#EBF1FF] text-[10px] font-bold text-[#0052FF]">
                  {i + 1}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="text-xs font-semibold text-[#0A0B0D]">
                    {o.corridor ?? `Corridor ${o.corridor_id}`}
                  </p>
                  <p className="mt-0.5 text-[11px] text-[#5B616E]">
                    {o.detail ?? `deploy ${o.units ?? 2} officers`}
                  </p>
                </div>
              </li>
            ))}
          </ul>
        </Panel>

        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#EEF0F3] bg-white px-3 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
          <p className="text-[10px] text-[#9397A0]">
            Grounded:{' '}
            <span className="font-medium text-[#5B616E]">{briefing?.grounded ? 'yes' : 'no'}</span>
          </p>
          <div className="flex flex-wrap gap-1.5">
            <PillButton variant="secondary" size="sm">
              Edit
            </PillButton>
            <PillButton size="sm" onClick={() => toast.success('Briefing approved & published')}>
              Approve & publish
            </PillButton>
            <PillButton variant="outline" size="sm">
              Export PDF
            </PillButton>
            <PillButton variant="outline" size="sm">
              Send to field
            </PillButton>
          </div>
        </div>
      </div>
    </PageScaffold>
  )
}