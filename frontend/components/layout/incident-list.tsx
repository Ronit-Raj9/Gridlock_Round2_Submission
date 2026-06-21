'use client'

import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { Check } from 'lucide-react'
import { api } from '@/lib/api/client'
import { formatTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { TierBadge } from '@/components/coinbase/primitives'
import type { Incident } from '@/types/api'

type Filter = 'all' | 'unacked' | 'acked'

function tierRank(tier: string) {
  const t = tier.toLowerCase()
  if (t === 'critical') return 0
  if (t === 'high' || t === 'warning') return 1
  return 2
}

function tierLabel(tier: string) {
  const t = tier.toLowerCase()
  if (t === 'critical') return 'Critical'
  if (t === 'high' || t === 'warning') return 'Warning'
  return 'Watch'
}

interface IncidentListProps {
  incidents: Incident[]
  onAcknowledge: (id: string) => void
  /** Incident clicked on the map — surfaced as a detail card at the top. */
  selectedId?: string | null
}

export function IncidentList({ incidents, onAcknowledge, selectedId }: IncidentListProps) {
  const [filter, setFilter] = useState<Filter>('unacked')
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})

  const selected = useMemo(
    () => (selectedId ? incidents.find((i) => i.id === selectedId) ?? null : null),
    [incidents, selectedId],
  )

  const filtered = useMemo(() => {
    if (filter === 'unacked') return incidents.filter((i) => !i.acked)
    if (filter === 'acked') return incidents.filter((i) => i.acked)
    return incidents
  }, [incidents, filter])

  const grouped = useMemo(() => {
    const groups = new Map<string, Incident[]>()
    for (const inc of filtered) {
      const key = tierLabel(inc.tier)
      const list = groups.get(key) ?? []
      list.push(inc)
      groups.set(key, list)
    }
    for (const [, list] of groups) {
      list.sort((a, b) => tierRank(a.tier) - tierRank(b.tier) || b.ts.localeCompare(a.ts))
    }
    return [...groups.entries()].sort(([a], [b]) => {
      const order = ['Critical', 'Warning', 'Watch']
      return order.indexOf(a) - order.indexOf(b)
    })
  }, [filtered])

  const unackedCount = incidents.filter((i) => !i.acked).length

  async function handleAck(id: string) {
    try {
      await api.ackIncident(id)
    } catch {
      /* local fallback */
    }
    onAcknowledge(id)
    toast.success('Acknowledged')
  }

  if (incidents.length === 0) {
    return (
      <div className="py-10 text-center">
        <p className="text-sm font-medium text-[#0A0B0D]">No active incidents</p>
        <p className="mt-1 text-xs text-[#9397A0]">Alerts will appear here in real time</p>
      </div>
    )
  }

  return (
    <div className="flex flex-col">
      {selected && (
        <div className="mb-2.5 rounded-2xl border border-[#0052FF]/25 bg-[#F5F8FF] p-3">
          <div className="flex items-center justify-between gap-2">
            <p className="truncate text-[13px] font-bold text-[#0A0B0D]">{selected.type}</p>
            <TierBadge tier={selected.tier} />
          </div>
          <p className="mt-0.5 text-[11px] text-[#5B616E]">
            {selected.corridor_name ?? `Corridor ${selected.corridor}`}
          </p>
          <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[10px] tabular-nums text-[#9397A0]">
            <span>{formatTime(selected.ts)}</span>
            {selected.risk != null && <span>risk {selected.risk.toFixed(1)}</span>}
            <span>#{selected.id}</span>
          </div>
          {!selected.acked && (
            <button
              type="button"
              onClick={() => handleAck(selected.id)}
              className="mt-2 rounded-md bg-[#0052FF] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#014CEC]"
            >
              Acknowledge
            </button>
          )}
        </div>
      )}

      <div className="mb-2 flex items-center justify-between gap-2 px-0.5">
        <div className="flex gap-1">
          {(
            [
              { id: 'unacked' as const, label: 'Open', count: unackedCount },
              { id: 'all' as const, label: 'All', count: incidents.length },
              { id: 'acked' as const, label: 'Done', count: incidents.length - unackedCount },
            ] as const
          ).map((tab) => (
            <button
              key={tab.id}
              type="button"
              onClick={() => setFilter(tab.id)}
              className={cn(
                'flex items-center gap-1 rounded-md px-2 py-1 text-[11px] font-medium transition-colors',
                filter === tab.id
                  ? 'bg-[#EBF1FF] text-[#0052FF]'
                  : 'text-[#9397A0] hover:bg-white hover:text-[#5B616E]',
              )}
            >
              {tab.label}
              <span
                className={cn(
                  'tabular-nums',
                  filter === tab.id ? 'text-[#0052FF]' : 'text-[#9397A0]',
                )}
              >
                {tab.count}
              </span>
            </button>
          ))}
        </div>
      </div>

      {filtered.length === 0 ? (
        <p className="py-6 text-center text-xs text-[#9397A0]">
          {filter === 'unacked' ? 'All incidents acknowledged' : 'No incidents in this view'}
        </p>
      ) : (
        <div className="space-y-3">
          {grouped.map(([group, items]) => {
            const isCollapsed = collapsed[group] ?? false
            return (
              <section key={group}>
                <button
                  type="button"
                  onClick={() => setCollapsed((c) => ({ ...c, [group]: !isCollapsed }))}
                  className="mb-1 flex w-full items-center justify-between rounded-md px-1 py-0.5 text-left hover:bg-white/80"
                >
                  <span className="text-[10px] font-semibold uppercase tracking-wide text-[#9397A0]">
                    {group}
                  </span>
                  <span className="text-[10px] tabular-nums text-[#9397A0]">
                    {items.length} {isCollapsed ? '▸' : '▾'}
                  </span>
                </button>

                {!isCollapsed && (
                  <ul className="overflow-hidden rounded-xl border border-[#EEF0F3] bg-white divide-y divide-[#EEF0F3]">
                    {items.map((inc) => (
                      <li
                        key={inc.id}
                        className={cn(
                          'flex items-center gap-2 px-2.5 py-2 transition-colors hover:bg-[#F9FAFB]',
                          !inc.acked && inc.tier === 'critical' && 'bg-[#FFF0F0]/40',
                          !inc.acked && inc.tier !== 'critical' && 'bg-[#FFF4EC]/30',
                          inc.acked && 'opacity-60',
                          inc.id === selectedId && 'ring-1 ring-inset ring-[#0052FF]/40',
                        )}
                      >
                        <TierBadge tier={inc.tier} />
                        <div className="min-w-0 flex-1">
                          <p className="truncate text-xs font-medium text-[#0A0B0D]">
                            {inc.corridor_name ?? `Corridor ${inc.corridor}`}
                          </p>
                          <p className="truncate text-[10px] text-[#9397A0]">{inc.type}</p>
                        </div>
                        <span className="shrink-0 text-[10px] tabular-nums text-[#9397A0]">
                          {formatTime(inc.ts)}
                        </span>
                        {inc.acked ? (
                          <span className="flex h-6 w-6 shrink-0 items-center justify-center text-[#098551]">
                            <Check className="h-3.5 w-3.5" />
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => handleAck(inc.id)}
                            className="shrink-0 rounded-md bg-[#0052FF] px-2 py-1 text-[10px] font-medium text-white hover:bg-[#014CEC]"
                          >
                            Ack
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
            )
          })}
        </div>
      )}
    </div>
  )
}