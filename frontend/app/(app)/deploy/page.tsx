'use client'

import { useMemo, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { shiftPlanToDeployView } from '@/lib/shift-plan'
import { useShiftContext } from '@/hooks/use-shift-context'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { PillButton, SegmentedTabs } from '@/components/coinbase/primitives'
import { cn } from '@/lib/utils'
import type { ShiftPlanDeployView } from '@/types/api'

function MetricCard({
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
    <div className="flex min-w-0 flex-1 flex-col justify-center rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className={cn('mt-0.5 text-base font-bold tabular-nums leading-none text-[#0A0B0D] lg:text-lg', accent)}>
        {value}
      </p>
      {hint && <p className="mt-1 text-[10px] text-[#9397A0]">{hint}</p>}
    </div>
  )
}

export default function DeployPage() {
  const { date } = useShiftContext()
  const [activeShift, setActiveShift] = useState(0)
  const [approved, setApproved] = useState<Record<number, boolean>>({})

  const { data: plan, isLoading, refetch } = useQuery({
    queryKey: ['shift-plan', date],
    queryFn: () => api.shiftPlan(date),
  })

  const shiftItem = plan?.shifts[activeShift]

  const shift: ShiftPlanDeployView | undefined = useMemo(() => {
    if (!shiftItem) return undefined
    return shiftPlanToDeployView(shiftItem)
  }, [shiftItem])

  const publishMut = useMutation({
    mutationFn: (shiftPlan: ShiftPlanDeployView) =>
      api.publishDeployment({
        date,
        shift: (shiftPlan.shift + 1) as 1 | 2,
        placement: shiftPlan.placement,
        note: `Shift plan ${shiftPlan.label} published`,
      }),
    onSuccess: () => toast.success('Shift plan published & audited'),
    onError: () => toast.error('Publish failed — is backend running?'),
  })

  const shiftOptions = (plan?.shifts ?? []).map((s) => ({
    id: String(s.shift),
    label: s.label,
  }))

  return (
    <PageScaffold
      title="Shift Deployment Plan"
      subtitle="Multi-shift view — attendance gaps, humane cap (max 3 relocations/shift)"
      meta={<p className="font-mono text-[11px] tabular-nums text-[#9397A0]">{date}</p>}
      actions={
        <PillButton
          size="sm"
          className="h-7 px-3 text-xs"
          onClick={() => {
            refetch()
            toast.success('Plan refreshed')
          }}
          disabled={isLoading}
        >
          Refresh plan
        </PillButton>
      }
    >
      <div className="flex h-full min-h-0 flex-col gap-2 lg:gap-2.5">
        {shiftOptions.length > 0 && (
          <div className="shrink-0">
            <SegmentedTabs
              options={shiftOptions}
              value={String(activeShift)}
              onChange={(v) => setActiveShift(Number(v))}
            />
          </div>
        )}

        {isLoading && !shift && (
          <Panel bodyClassName="flex items-center justify-center px-4 py-12 text-sm text-[#9397A0]">
            Loading shift plan…
          </Panel>
        )}

        {shift && (
          <>
            <div className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4 lg:gap-2.5">
              <MetricCard label="Coverage" value={`${shift.coverage_pct.toFixed(1)}%`} />
              <MetricCard label="Response" value={`${shift.exp_resp_min?.toFixed(1) ?? '—'}m`} />
              <MetricCard
                label="Relocations"
                value={`${shift.relocations}/${shift.max_relocations}`}
                hint="humane cap"
              />
              <MetricCard
                label="Attendance gaps"
                value={String(shift.attendance_gaps)}
                accent="text-[#ED702F]"
              />
            </div>

            <Panel
              title={`Per-corridor units — ${shift.label}`}
              meta={<span className="font-mono text-[10px] text-[#9397A0]">{shift.hours}</span>}
              className="min-h-0 flex-1"
              bodyClassName="scroll-pane overflow-x-auto overflow-y-auto"
            >
              <table className="w-full min-w-[480px] text-sm">
                <thead className="sticky top-0 bg-white">
                  <tr className="border-b border-[#EEF0F3] text-left text-[11px] text-[#9397A0]">
                    <th className="px-3 py-2 pr-4 font-medium">Corridor</th>
                    <th className="px-3 py-2 font-medium">Present</th>
                    <th className="px-3 py-2 font-medium">Recommended</th>
                    <th className="px-3 py-2 font-medium">Δ</th>
                    <th className="px-3 py-2 font-medium">Gap</th>
                  </tr>
                </thead>
                <tbody>
                  {shift.rows.map((row) => (
                    <tr key={row.corridor_id} className="border-b border-[#F9FAFB] last:border-b-0">
                      <td className="px-3 py-2 pr-4 font-medium text-[#0A0B0D]">{row.corridor_name}</td>
                      <td className="px-3 py-2 tabular-nums text-[#5B616E]">{row.current_units}</td>
                      <td className="px-3 py-2 font-semibold tabular-nums text-[#0A0B0D]">{row.planned_units}</td>
                      <td
                        className={cn(
                          'px-3 py-2 tabular-nums',
                          row.delta > 0 ? 'text-[#098551]' : row.delta < 0 ? 'text-[#CF202F]' : 'text-[#5B616E]',
                        )}
                      >
                        {row.delta > 0 ? '+' : ''}
                        {row.delta}
                      </td>
                      <td className="px-3 py-2">
                        {row.attendance_gap && (
                          <span className="rounded-full bg-[#FFF4EC] px-2 py-0.5 text-[10px] font-semibold text-[#ED702F]">
                            GAP
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </Panel>

            <div className="flex shrink-0 flex-wrap items-center gap-2 rounded-xl border border-[#EEF0F3] bg-white px-3 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
              <PillButton
                size="sm"
                variant="secondary"
                onClick={() => {
                  setApproved((a) => ({ ...a, [shift.shift]: true }))
                  toast.success(`${shift.label} plan approved`)
                }}
                disabled={approved[shift.shift]}
              >
                {approved[shift.shift] ? 'Approved ✓' : `Approve ${shift.label}`}
              </PillButton>
              <PillButton
                size="sm"
                variant="dark"
                onClick={() => publishMut.mutate(shift)}
                disabled={!approved[shift.shift] || publishMut.isPending}
              >
                Publish {shift.label} →
              </PillButton>
            </div>
          </>
        )}
      </div>
    </PageScaffold>
  )
}