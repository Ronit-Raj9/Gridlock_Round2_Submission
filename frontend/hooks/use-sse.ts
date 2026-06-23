'use client'

import { useEffect, useRef } from 'react'
import { toast } from 'sonner'
import { SSE_BASE } from '@/lib/env'
import { api } from '@/lib/api/client'
import { normalizeTier, useAlertStore } from '@/stores/alert-store'
import { useUiStore } from '@/stores/ui-store'
import type { Incident } from '@/types/api'
import type { ShiftId } from '@/types/domain'

function parseIncident(raw: Incident & { replay?: boolean }): Incident {
  return {
    id: raw.id,
    corridor: raw.corridor,
    corridor_name: raw.corridor_name,
    type: raw.type,
    tier: normalizeTier(raw.tier) === 'warning' ? 'high' : raw.tier,
    ts: raw.ts,
    risk: raw.risk,
    acked: raw.acked ?? false,
  }
}

function parseTierAlert(raw: {
  id?: string
  corridor_id?: number
  corridor?: number
  corridor_name?: string
  tier?: string
  message?: string
  ts?: string
  risk?: number
  lambda_upper?: number
  replay?: boolean
}): Incident {
  const corridor = raw.corridor ?? raw.corridor_id ?? 0
  const tierRaw = raw.tier ?? 'watch'
  return {
    id: raw.id ?? `tier-${corridor}-${raw.ts ?? Date.now()}`,
    corridor,
    corridor_name: raw.corridor_name ?? null,
    type: raw.message?.split('—')[0]?.trim() ?? 'Proactive alert',
    tier: normalizeTier(tierRaw) === 'warning' ? 'high' : tierRaw,
    ts: raw.ts ?? new Date().toISOString(),
    risk: raw.risk ?? raw.lambda_upper ?? null,
    acked: false,
  }
}

/** One shared EventSource — safe when shell + legacy page hooks both call useSSE. */
let sharedEs: EventSource | null = null
let sharedKey = ''
let sharedRefCount = 0
let sharedShowToasts = false

function closeSharedEs() {
  sharedEs?.close()
  sharedEs = null
  sharedKey = ''
}

function openSharedEs(date: string, shift: ShiftId) {
  const key = `${date}:${shift}`
  if (sharedEs && sharedKey === key) return

  closeSharedEs()
  sharedKey = key
  const url = `${SSE_BASE}?date=${encodeURIComponent(date)}&shift=${shift}&interval=2`
  sharedEs = new EventSource(url)

  sharedEs.addEventListener('stream.open', () => {
    useUiStore.getState().setConnectionLive(true)
  })

  sharedEs.addEventListener('incident.new', (ev) => {
    try {
      const raw = JSON.parse((ev as MessageEvent).data) as Incident & { replay?: boolean }
      const inc = parseIncident(raw)
      useAlertStore.getState().addIncident(inc)
      if (sharedShowToasts && !raw.replay && !inc.acked) {
        const tier = normalizeTier(inc.tier)
        toast(`${inc.type} — ${inc.corridor_name ?? `C${inc.corridor}`}`, {
          description: `${tier.toUpperCase()} tier · proactive alert`,
          action: { label: 'View', onClick: () => useUiStore.getState().setDrawer('incidents') },
        })
      }
    } catch {
      /* ignore malformed */
    }
  })

  sharedEs.addEventListener('alert.tier', (ev) => {
    try {
      const raw = JSON.parse((ev as MessageEvent).data) as Parameters<typeof parseTierAlert>[0] & {
        replay?: boolean
      }
      const inc = parseTierAlert(raw)
      useAlertStore.getState().addIncident(inc)
      if (sharedShowToasts && !raw.replay && !inc.acked) {
        const tier = normalizeTier(inc.tier)
        toast(`Tier escalation — ${inc.corridor_name ?? `C${inc.corridor}`}`, {
          description: `${tier.toUpperCase()} · proactive anomaly agent`,
          action: { label: 'View', onClick: () => useUiStore.getState().setDrawer('incidents') },
        })
      }
    } catch {
      /* ignore malformed */
    }
  })

  sharedEs.onerror = () => {
    useUiStore.getState().setConnectionLive(false)
  }
}

export function useSSE(date: string, shift: ShiftId, options?: { toasts?: boolean }) {
  const showToasts = options?.toasts ?? false
  const mounted = useRef(false)

  useEffect(() => {
    mounted.current = true
    let cancelled = false

    async function bootstrap() {
      try {
        const list = await api.incidents(date, shift)
        if (!cancelled) useAlertStore.getState().setIncidents(list.incidents)
      } catch {
        /* SSE may still work */
      }
    }

    bootstrap()

    sharedRefCount += 1
    if (showToasts) sharedShowToasts = true
    openSharedEs(date, shift)

    return () => {
      cancelled = true
      mounted.current = false
      sharedRefCount = Math.max(0, sharedRefCount - 1)
      if (sharedRefCount === 0) {
        sharedShowToasts = false
        closeSharedEs()
      }
    }
  }, [date, shift, showToasts])
}
