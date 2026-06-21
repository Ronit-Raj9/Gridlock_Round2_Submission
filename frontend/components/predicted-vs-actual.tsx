'use client'

import { useMemo } from 'react'
import { Target } from 'lucide-react'
import type { ForecastRow } from '@/types/api'
import type { ReplayEvent } from '@/lib/replay'
import { cn } from '@/lib/utils'

interface Props {
  /** Real /forecast rows for the active shift. */
  forecast: ForecastRow[]
  /** Events that have ARRIVED so far at the current clock tick. */
  arrived: ReplayEvent[]
  /** Top-k forecast corridors to score against (default 5). */
  k?: number
  className?: string
}

/**
 * The ML credibility moment: did the forecast's top-k risk corridors actually
 * see incidents today? Recomputes live as the clock reveals more events.
 *   "forecast flagged N · M landed there · hit-rate X%"
 */
export function PredictedVsActual({ forecast, arrived, k = 5, className }: Props) {
  const { flagged, landed, hitRate } = useMemo(() => {
    const topK = [...forecast]
      .filter((f) => Number.isFinite(f.lambda_upper))
      .sort((a, b) => b.lambda_upper - a.lambda_upper)
      .slice(0, k)
    const flaggedIds = new Set(topK.map((f) => f.corridor_id))
    const landedIds = new Set<number>()
    for (const e of arrived) {
      if (e.corridor_id != null && flaggedIds.has(e.corridor_id)) landedIds.add(e.corridor_id)
    }
    const flaggedN = flaggedIds.size
    const landedN = landedIds.size
    return {
      flagged: flaggedN,
      landed: landedN,
      hitRate: flaggedN > 0 ? Math.round((landedN / flaggedN) * 100) : null,
    }
  }, [forecast, arrived, k])

  if (!flagged) return null

  const strong = hitRate != null && hitRate >= 50
  return (
    <span
      title="Forecast top-k risk corridors vs corridors where events actually landed today (so far)"
      className={cn(
        'inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border px-2.5 py-1 text-[11px] font-medium',
        strong
          ? 'border-[#098551]/20 bg-[#E8F5EE] text-[#098551]'
          : 'border-[#EEF0F3] bg-white text-[#5B616E]',
        className,
      )}
    >
      <Target className="h-3.5 w-3.5" />
      Forecast flagged <span className="font-mono font-semibold tabular-nums">{flagged}</span>
      <span className="text-[#9397A0]">·</span>
      <span className="font-mono font-semibold tabular-nums">{landed}</span> landed
      {hitRate != null && (
        <>
          <span className="text-[#9397A0]">·</span>
          hit-rate <span className="font-mono font-semibold tabular-nums">{hitRate}%</span>
        </>
      )}
    </span>
  )
}
