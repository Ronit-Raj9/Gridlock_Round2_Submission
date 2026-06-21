'use client'

import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Ambulance, Crown, ArrowRight } from 'lucide-react'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'
import { PillButton, SegmentedTabs } from '@/components/coinbase/primitives'
import type { GreenCorridorRes } from '@/types/api'

type ConflictMode = 'vip' | 'ambulance' | 'both'

export default function GreenCorridorPage() {
  const [mode, setMode] = useState<ConflictMode>('both')
  const [origin, setOrigin] = useState(11)
  const [dest, setDest] = useState(7)
  const [plan, setPlan] = useState<GreenCorridorRes | null>(null)

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })

  const planMut = useMutation({
    mutationFn: () =>
      api.greenCorridorPlan({
        origin_corridor: origin,
        dest_corridor: dest,
        priority: mode,
      }),
    onSuccess: (res) => {
      setPlan(res)
      toast.success('Green corridor plan generated')
    },
    onError: () => toast.error('Green corridor plan failed'),
  })

  const conflict = plan?.conflict?.detected

  return (
    <div className="flex flex-col gap-2">
      <Panel
        title="Green corridor resolver"
        meta={
          <span className="text-[10px] text-[#9397A0]">
            F29 — POST /green-corridor/plan · VIP vs ambulance conflict
          </span>
        }
        bodyClassName="space-y-3 px-3 py-2.5"
      >
        <SegmentedTabs
          options={[
            { id: 'vip' as const, label: 'VIP only' },
            { id: 'ambulance' as const, label: 'Ambulance only' },
            { id: 'both' as const, label: 'Conflict' },
          ]}
          value={mode}
          onChange={setMode}
        />
        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
          <label className="text-xs">
            Origin corridor
            <select
              value={origin}
              onChange={(e) => setOrigin(Number(e.target.value))}
              className="mt-1 h-9 w-full rounded-full border px-3 text-xs"
            >
              {corridors.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
          <label className="text-xs">
            Destination corridor
            <select
              value={dest}
              onChange={(e) => setDest(Number(e.target.value))}
              className="mt-1 h-9 w-full rounded-full border px-3 text-xs"
            >
              {corridors.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        </div>
        <PillButton
          size="sm"
          className="h-9 px-3 text-xs"
          onClick={() => planMut.mutate()}
          disabled={planMut.isPending}
        >
          {planMut.isPending ? 'Planning…' : 'Plan green corridor'}
        </PillButton>
      </Panel>

      {plan && (
        <>
          <div className="grid gap-2 md:grid-cols-2">
            <Panel title="Route" bodyClassName="space-y-2 px-3 py-2.5">
              <div className="flex items-center gap-2">
                <Crown className="h-4 w-4 text-[#ED702F]" />
                <p className="text-xs text-[#5B616E]">{plan.route_names.join(' → ')}</p>
              </div>
              <p className="text-lg font-bold tabular-nums text-[#0A0B0D]">ETA {plan.eta_min} min</p>
              <p className="text-[10px] text-[#9397A0]">Pre-clear {plan.junctions.length} junctions</p>
            </Panel>

            <Panel title="Signal preempt" bodyClassName="space-y-2 px-3 py-2.5">
              <div className="flex items-center gap-2">
                <Ambulance className="h-4 w-4 text-[#CF202F]" />
                <p className="text-xs text-[#5B616E]">{plan.preempt.length} corridors on green wave</p>
              </div>
              <p className="text-[10px] text-[#9397A0]">Junctions: {plan.junctions.join(', ')}</p>
            </Panel>
          </div>

          {conflict && plan.conflict && (
            <Panel className="border-[#CF202F]/20" bodyClassName="space-y-2 px-3 py-2.5">
              <h3 className="text-xs font-bold text-[#CF202F]">Conflict at {plan.conflict.junction}</h3>
              <p className="text-xs text-[#5B616E]">{plan.conflict.resolution}</p>
              <p className="text-[10px] text-[#9397A0]">Priority: {plan.conflict.priority}</p>
            </Panel>
          )}

          <Panel className="bg-[#EBF1FF]/50" bodyClassName="space-y-1.5 px-3 py-2.5">
            <div className="flex items-center gap-2">
              <ArrowRight className="h-4 w-4 text-[#0052FF]" />
              <p className="text-xs font-semibold text-[#0A0B0D]">Plan logged</p>
            </div>
            <p className="text-[10px] text-[#9397A0]">
              {plan.basis} · Proposal — requires DCP approval
            </p>
          </Panel>
        </>
      )}
    </div>
  )
}