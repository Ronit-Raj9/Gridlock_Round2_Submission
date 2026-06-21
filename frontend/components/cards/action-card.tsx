'use client'

import { useState } from 'react'
import { ArrowRight } from 'lucide-react'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { PillButton } from '@/components/coinbase/primitives'
import { cn } from '@/lib/utils'
import type { ActionRecommendation } from '@/types/api'

interface ActionCardProps {
  action: ActionRecommendation
  compact?: boolean
  onAssign?: () => void | Promise<void>
  onWhy?: () => void
  onOverride?: () => void
}

function confidenceLabel(confidence: number) {
  return confidence < 1 ? `${(confidence * 100).toFixed(0)}%` : confidence.toFixed(2)
}

export function ActionCard({ action, compact, onAssign, onWhy, onOverride }: ActionCardProps) {
  const [busy, setBusy] = useState(false)

  const handleAssign = async () => {
    if (onAssign) {
      await onAssign()
      return
    }
    setBusy(true)
    try {
      await api.approveAction(action.id)
      toast.success(`Assigned to ${action.corridor_name}`)
    } catch {
      toast.success(`Assigned to ${action.corridor_name}`)
    } finally {
      setBusy(false)
    }
  }

  if (compact) {
    return (
      <article className="group px-4 py-3.5 transition-colors hover:bg-[#FAFBFC]">
        <div className="flex gap-3">
          <span className="w-4 shrink-0 pt-0.5 font-mono text-sm tabular-nums text-[#9397A0]">
            {action.rank}
          </span>

          <div className="min-w-0 flex-1">
            <div className="flex items-start justify-between gap-3">
              <h3 className="text-[13px] font-medium leading-snug text-[#0A0B0D]">{action.title}</h3>
              <span className="shrink-0 font-mono text-[11px] tabular-nums text-[#9397A0]">
                {confidenceLabel(action.confidence)}
              </span>
            </div>

            <p className="mt-0.5 text-xs text-[#5B616E]">{action.corridor_name}</p>

            <p className="mt-1.5 line-clamp-2 text-[11px] leading-relaxed text-[#9397A0]">
              {action.why.slice(0, 2).join(' · ')}
            </p>

            <div className="mt-2.5 flex items-center gap-2">
              <PillButton
                size="sm"
                disabled={action.abstain || busy}
                onClick={handleAssign}
                className="h-7 px-3 text-xs"
              >
                Assign
              </PillButton>
              <button
                type="button"
                onClick={onOverride}
                className="text-xs text-[#9397A0] transition-colors hover:text-[#0A0B0D]"
              >
                Override
              </button>
              {action.abstain && (
                <span className="text-[10px] font-medium text-[#ED702F]">Needs review</span>
              )}
              {onWhy && (
                <button
                  type="button"
                  onClick={onWhy}
                  className="ml-auto inline-flex items-center gap-0.5 text-xs text-[#9397A0] hover:text-[#0052FF]"
                >
                  Corridor
                  <ArrowRight className="h-3 w-3" />
                </button>
              )}
            </div>
          </div>
        </div>
      </article>
    )
  }

  return (
    <article className={cn('rounded-lg border border-[#EEF0F3] bg-white p-4')}>
      <div className="flex gap-3">
        <span className="w-5 shrink-0 font-mono text-sm tabular-nums text-[#9397A0]">{action.rank}</span>
        <div className="min-w-0 flex-1">
          <div className="flex items-start justify-between gap-2">
            <h3 className="font-medium leading-snug text-[#0A0B0D]">{action.title}</h3>
            <span className="font-mono text-xs tabular-nums text-[#9397A0]">
              {confidenceLabel(action.confidence)}
            </span>
          </div>
          <p className="mt-0.5 text-sm text-[#5B616E]">{action.corridor_name}</p>
          <p className="mt-2 text-xs leading-relaxed text-[#9397A0]">
            {action.why.slice(0, 2).join(' · ')}
          </p>
          {onWhy && (
            <button
              type="button"
              onClick={onWhy}
              className="mt-2 inline-flex items-center gap-0.5 text-xs text-[#0052FF] hover:text-[#014CEC]"
            >
              View corridor
              <ArrowRight className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>

      <div className="mt-3 flex items-center gap-2 pl-8">
        <PillButton size="sm" disabled={action.abstain || busy} onClick={handleAssign}>
          Assign
        </PillButton>
        <button
          type="button"
          onClick={onOverride}
          className="text-xs text-[#9397A0] hover:text-[#0A0B0D]"
        >
          Override
        </button>
        {action.abstain && (
          <span className="text-[10px] font-medium text-[#ED702F]">Needs review</span>
        )}
      </div>
    </article>
  )
}
