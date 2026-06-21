'use client'

import { useEffect, useState } from 'react'
import { toast } from 'sonner'
import { X } from 'lucide-react'
import { api } from '@/lib/api/client'
import { formatTime } from '@/lib/format'
import { useAlertStore } from '@/stores/alert-store'
import { useUiStore } from '@/stores/ui-store'
import { TierBadge, PillButton } from '@/components/coinbase/primitives'
import type { Incident } from '@/types/api'

function useActiveAlert() {
  const toastQueue = useAlertStore((s) => s.toastQueue)
  const [active, setActive] = useState<Incident | null>(null)

  useEffect(() => {
    if (!active && toastQueue.length > 0) {
      setActive(toastQueue[0])
    }
  }, [toastQueue, active])

  return { active, setActive }
}

/** Live alert row at top of action queue. */
export function AlertSideBanner() {
  const popToast = useAlertStore((s) => s.popToast)
  const acknowledge = useAlertStore((s) => s.acknowledge)
  const dismiss = useAlertStore((s) => s.dismiss)
  const drawer = useUiStore((s) => s.drawer)
  const setDrawer = useUiStore((s) => s.setDrawer)
  const { active, setActive } = useActiveAlert()

  if (!active || drawer === 'incidents') return null

  async function handleAck(id: string) {
    try {
      await api.ackIncident(id)
    } catch {
      /* local fallback */
    }
    acknowledge(id)
    toast.success('Acknowledged')
    popToast()
    setActive(null)
  }

  function handleDismiss(id: string) {
    dismiss(id)
    popToast()
    setActive(null)
  }

  const accent = active.tier === 'critical' ? '#CF202F' : '#ED702F'

  return (
    <div
      className="border-b border-[#EEF0F3] bg-[#FFFCFA] px-4 py-3"
      style={{ boxShadow: `inset 3px 0 0 ${accent}` }}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-2">
            <TierBadge tier={active.tier} />
            <span className="font-mono text-[11px] tabular-nums text-[#9397A0]">
              {formatTime(active.ts)}
            </span>
          </div>
          <p className="mt-1.5 text-[13px] font-medium text-[#0A0B0D]">{active.type}</p>
          <p className="mt-0.5 truncate text-xs text-[#5B616E]">{active.corridor_name}</p>
        </div>
        <button
          type="button"
          onClick={() => handleDismiss(active.id)}
          className="rounded-md p-1 text-[#9397A0] hover:bg-white hover:text-[#0A0B0D]"
          aria-label="Dismiss alert"
        >
          <X className="h-3.5 w-3.5" />
        </button>
      </div>
      <div className="mt-2.5 flex items-center gap-2">
        <PillButton size="sm" onClick={() => handleAck(active.id)} className="h-7 px-3 text-xs">
          Acknowledge
        </PillButton>
        <button
          type="button"
          onClick={() => setDrawer('incidents', true)}
          className="text-xs text-[#0052FF] hover:text-[#014CEC]"
        >
          All alerts
        </button>
      </div>
    </div>
  )
}

export function AlertToastFeed() {
  return null
}
