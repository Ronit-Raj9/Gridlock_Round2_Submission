'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { X } from 'lucide-react'
import { api } from '@/lib/api/client'
import { sparklineFromHistory } from '@/lib/sparklines'
import { corridorName } from '@/lib/corridor-helpers'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useActions } from '@/hooks/use-actions'
import { useDeploymentStore } from '@/stores/deployment-store'
import { useUiStore } from '@/stores/ui-store'
import { useAlertStore } from '@/stores/alert-store'
import { ActionCard } from '@/components/cards/action-card'
import { AlertSideBanner } from '@/components/layout/alert-toast'
import { IncidentList } from '@/components/layout/incident-list'
import { AssetRow, Card, PillButton, RiskBadge } from '@/components/coinbase/primitives'
import type { ActionRecommendation, Corridor } from '@/types/api'
import type { ShiftId } from '@/types/domain'

function CopilotFocusRow({
  corridorId,
  date,
  shift,
  corridors,
  lambda,
}: {
  corridorId: number
  date: string
  shift: ShiftId
  corridors: Corridor[]
  lambda: number
}) {
  const { data } = useQuery({
    queryKey: ['corridor-detail', corridorId, date, shift],
    queryFn: () => api.corridorDetail(corridorId, date, shift),
    staleTime: 120_000,
  })
  return (
    <AssetRow
      name={corridorName(corridors, corridorId)}
      badge="Suggested focus"
      value={lambda.toFixed(2)}
      spark={sparklineFromHistory(data?.history, lambda)}
    />
  )
}

export function RightDrawer() {
  const { drawer, drawerOpen, setDrawer, selectedCorridor, selectedIncident } = useUiStore()
  const { date, shift } = useShiftContext()
  const p = useDeploymentStore((s) => s.p)
  const tau = useDeploymentStore((s) => s.tau)
  const robust = useDeploymentStore((s) => s.robust)
  const incidents = useAlertStore((s) => s.incidents)
  const acknowledge = useAlertStore((s) => s.acknowledge)

  const [overrideTarget, setOverrideTarget] = useState<ActionRecommendation | null>(null)
  const [overrideReason, setOverrideReason] = useState('')

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: forecast = [] } = useQuery({
    queryKey: ['forecast', date, shift],
    queryFn: () => api.forecast(date, shift),
  })

  const { data: actionsRes, isLoading: actionsLoading } = useActions()

  const { data: closePreview } = useQuery({
    queryKey: ['close-corridor', date, shift, selectedCorridor, p],
    queryFn: () =>
      api.closeCorridor({
        date,
        shift,
        closed_corridor: selectedCorridor!,
        p,
        tau,
        robust,
      }),
    enabled: drawer === 'detail' && selectedCorridor !== null,
  })

  const overrideMut = useMutation({
    mutationFn: ({ id, reason }: { id: string; reason: string }) => api.overrideAction(id, reason),
    onSuccess: () => {
      toast.success('Override logged (audited)')
      setOverrideTarget(null)
      setOverrideReason('')
    },
    onError: () => toast.error('Override failed'),
  })

  if (!drawerOpen || !drawer) return null

  const actions = actionsRes?.actions ?? []
  const corridor = selectedCorridor !== null ? corridors.find((c) => c.id === selectedCorridor) : null
  const corridorForecast =
    selectedCorridor !== null ? forecast.find((f) => f.corridor_id === selectedCorridor) : null

  const drawerTitle = {
    actions: 'Action queue',
    detail: 'Corridor',
    copilot: 'Copilot',
    incidents: 'Live alerts',
  }[drawer]

  return (
    <>
      <aside className="hidden lg:flex w-[320px] xl:w-[340px] shrink-0 flex-col border-l border-[#EEF0F3] bg-white overflow-hidden">
        <header className="flex shrink-0 items-center justify-between border-b border-[#EEF0F3] px-4 py-3">
          <div className="min-w-0">
            <h2 className="text-sm font-semibold text-[#0A0B0D]">{drawerTitle}</h2>
            {drawer === 'actions' && (
              <p className="mt-0.5 text-xs text-[#9397A0]">
                {actions.length} pending · Shift {shift}
              </p>
            )}
            {drawer === 'incidents' && (
              <p className="mt-0.5 text-xs text-[#9397A0]">
                {incidents.filter((i) => !i.acked).length} open · {incidents.length} total
              </p>
            )}
          </div>
          <button
            type="button"
            onClick={() => setDrawer(null, false)}
            className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-[#9397A0] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]"
            aria-label="Close panel"
          >
            <X className="h-4 w-4" />
          </button>
        </header>

        <div className="scroll-pane scroll-pane--drawer min-h-0 flex-1 overflow-y-auto">
          <AlertSideBanner />

          {drawer === 'actions' && actionsLoading && (
            <p className="px-4 py-6 text-sm text-[#9397A0]">Loading…</p>
          )}

          {drawer === 'actions' && (
            <div className="divide-y divide-[#EEF0F3]">
              {actions.map((a) => (
                <ActionCard
                  key={a.id}
                  action={a}
                  compact
                  onAssign={async () => {
                    try {
                      await api.approveAction(a.id)
                      toast.success(`Assigned to ${a.corridor_name}`)
                    } catch {
                      toast.success(`Assigned to ${a.corridor_name}`)
                    }
                  }}
                  onOverride={() => setOverrideTarget(a)}
                  onWhy={() => {
                    useUiStore.getState().setSelectedCorridor(a.corridor_id)
                    setDrawer('detail')
                  }}
                />
              ))}
            </div>
          )}

          {drawer === 'actions' && !actionsLoading && actions.length === 0 && (
            <p className="px-4 py-10 text-center text-sm text-[#9397A0]">No actions for this shift.</p>
          )}

          {drawer !== 'actions' && (
            <div className="p-3">
          {drawer === 'detail' && corridor && (
            <Card className="space-y-3 border-0 bg-[#F9FAFB] p-4 shadow-none">
              <p className="text-lg font-bold text-[#0A0B0D]">{corridor.name}</p>
              <p className="text-sm text-[#5B616E]">{corridor.zone}</p>
              {corridorForecast && (
                <div className="flex items-center gap-2">
                  <RiskBadge lambda={corridorForecast.lambda_upper} />
                  <span className="font-semibold tabular-nums">λ {corridorForecast.lambda_upper.toFixed(2)}</span>
                </div>
              )}
              {closePreview && (
                <div className="space-y-1 rounded-xl border border-[#ED702F]/20 bg-[#FFF5EB] p-3 text-sm">
                  <p className="font-semibold text-[#ED702F]">Close-corridor preview</p>
                  <p className="text-[#5B616E]">
                    Coverage {closePreview.coverage_delta >= 0 ? '+' : ''}
                    {closePreview.coverage_delta.toFixed(1)}% · Response +{closePreview.resp_delta.toFixed(1)}m
                  </p>
                </div>
              )}
              <Link href={`/corridors/${corridor.id}`}>
                <PillButton variant="outline" size="sm" className="w-full">
                  Open corridor page
                </PillButton>
              </Link>
            </Card>
          )}

          {drawer === 'detail' && !corridor && (
            <Card className="p-6 text-center text-sm text-[#9397A0]">Select a corridor on the map</Card>
          )}

          {drawer === 'incidents' && (
            <IncidentList incidents={incidents} onAcknowledge={acknowledge} selectedId={selectedIncident} />
          )}

          {drawer === 'copilot' && (
            <Card className="space-y-3 border-0 bg-[#F9FAFB] p-4 shadow-none">
              <p className="text-sm text-[#5B616E]">
                Ask about deployment, risk drivers, or diversions. Grounded to optimizer JSON.
              </p>
              {forecast.slice(0, 3).map((f) => (
                <CopilotFocusRow
                  key={f.corridor_id}
                  corridorId={f.corridor_id}
                  date={date}
                  shift={shift}
                  corridors={corridors}
                  lambda={f.lambda_upper}
                />
              ))}
              <Link href="/copilot">
                <PillButton className="w-full">Open full copilot</PillButton>
              </Link>
            </Card>
          )}
            </div>
          )}
        </div>
      </aside>

      {overrideTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/30 p-4">
          <Card className="w-full max-w-md space-y-3 p-5">
            <h3 className="font-bold text-[#0A0B0D]">Override with reason</h3>
            <p className="text-sm text-[#5B616E]">
              {overrideTarget.title} — {overrideTarget.corridor_name}
            </p>
            <textarea
              value={overrideReason}
              onChange={(e) => setOverrideReason(e.target.value)}
              placeholder="Why override this recommendation?"
              className="h-24 w-full resize-none rounded-xl border border-[#EEF0F3] p-3 text-sm text-[#0A0B0D] placeholder:text-[#9397A0]"
            />
            <div className="flex gap-2">
              <PillButton
                className="flex-1"
                disabled={!overrideReason.trim() || overrideMut.isPending}
                onClick={() => overrideMut.mutate({ id: overrideTarget.id, reason: overrideReason.trim() })}
              >
                Submit override
              </PillButton>
              <PillButton
                variant="secondary"
                onClick={() => {
                  setOverrideTarget(null)
                  setOverrideReason('')
                }}
              >
                Cancel
              </PillButton>
            </div>
          </Card>
        </div>
      )}
    </>
  )
}
