'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { AlertTriangle, ChevronRight } from 'lucide-react'
import { api } from '@/lib/api/client'
import { useShiftContext } from '@/hooks/use-shift-context'
import { TierBadge } from '@/components/coinbase/primitives'

export function AnomalyStrip() {
  const { date, shift } = useShiftContext()

  const { data } = useQuery({
    queryKey: ['anomalies', date, shift],
    queryFn: () => api.anomalies(date, shift),
    refetchInterval: 60_000,
  })

  const anomalies = data?.anomalies ?? []
  if (anomalies.length === 0) return null

  return (
    <div className="flex items-center gap-3 px-4 py-2 bg-[#FFF8F0] border border-[#ED702F]/20 rounded-[20px] overflow-x-auto">
      <div className="flex items-center gap-1.5 shrink-0 text-[#ED702F]">
        <AlertTriangle className="h-4 w-4" />
        <span className="text-xs font-bold uppercase tracking-wide">Anomaly agent</span>
      </div>
      <div className="flex items-center gap-2 flex-1 min-w-0">
        {anomalies.slice(0, 4).map((a) => {
          const tier = a.tier ?? a.severity
          const delta = a.delta_pct ?? Math.round((a.ratio - 1) * 100)
          return (
            <Link
              key={a.id ?? `anom-${a.corridor_id}`}
              href={`/corridors/${a.corridor_id}`}
              className="flex items-center gap-2 shrink-0 px-3 py-1.5 rounded-full bg-white border border-[#EEF0F3] hover:border-[#0052FF] hover:bg-[#EBF1FF] transition-all text-sm"
            >
              <TierBadge tier={tier} />
              <span className="font-medium text-[#0A0B0D] max-w-[140px] truncate">{a.corridor_name}</span>
              <span className="text-xs text-[#9397A0] tabular-nums">+{delta}%</span>
              <ChevronRight className="h-3.5 w-3.5 text-[#9397A0]" />
            </Link>
          )
        })}
      </div>
    </div>
  )
}