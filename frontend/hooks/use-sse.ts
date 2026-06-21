'use client'

import { useEffect } from 'react'
import { toast } from 'sonner'
import { SSE_BASE } from '@/lib/env'
import { api } from '@/lib/api/client'
import { normalizeTier, useAlertStore } from '@/stores/alert-store'
import { useKpiStore } from '@/stores/kpi-store'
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

export function useSSE(date: string, shift: ShiftId, options?: { toasts?: boolean }) {
  const addIncident = useAlertStore((s) => s.addIncident)
  const setIncidents = useAlertStore((s) => s.setIncidents)
  const setKpis = useKpiStore((s) => s.setKpis)
  const setConnectionLive = useUiStore((s) => s.setConnectionLive)
  const showToasts = options?.toasts ?? false

  useEffect(() => {
    let es: EventSource | null = null
    let cancelled = false

    async function bootstrap() {
      try {
        const list = await api.incidents(date, shift)
        if (!cancelled) setIncidents(list.incidents)
      } catch {
        /* SSE may still work */
      }
    }

    bootstrap()

    const url = `${SSE_BASE}?date=${encodeURIComponent(date)}&shift=${shift}&interval=2`
    es = new EventSource(url)

    es.addEventListener('stream.open', () => {
      if (!cancelled) setConnectionLive(true)
    })

    es.addEventListener('incident.new', (ev) => {
      try {
        const raw = JSON.parse((ev as MessageEvent).data) as Incident & { replay?: boolean }
        const inc = parseIncident(raw)
        if (!cancelled) {
          addIncident(inc)
          if (showToasts && !raw.replay && !inc.acked) {
            const tier = normalizeTier(inc.tier)
            toast(`${inc.type} — ${inc.corridor_name ?? `C${inc.corridor}`}`, {
              description: `${tier.toUpperCase()} tier · proactive alert`,
              action: { label: 'View', onClick: () => useUiStore.getState().setDrawer('incidents') },
            })
          }
        }
      } catch {
        /* ignore malformed */
      }
    })

    es.addEventListener('alert.tier', (ev) => {
      try {
        const raw = JSON.parse((ev as MessageEvent).data) as Incident & { replay?: boolean }
        const inc = parseIncident(raw)
        if (!cancelled) {
          addIncident(inc)
          if (showToasts && !raw.replay && !inc.acked) {
            const tier = normalizeTier(inc.tier)
            toast(`Tier escalation — ${inc.corridor_name ?? `C${inc.corridor}`}`, {
              description: `${tier.toUpperCase()} · proactive anomaly agent`,
              action: { label: 'View', onClick: () => useUiStore.getState().setDrawer('incidents') },
            })
          }
        }
      } catch {
        /* ignore */
      }
    })

    es.addEventListener('kpi.update', (ev) => {
      try {
        const kpi = JSON.parse((ev as MessageEvent).data) as {
          coverage?: number
          exp_resp?: number
          units?: number
          open?: number
        }
        if (!cancelled) {
          setKpis({
            coverage_pct: kpi.coverage ?? 0,
            exp_resp_min: kpi.exp_resp ?? 0,
            units: kpi.units ?? 0,
            open_incidents: kpi.open ?? 0,
          })
        }
      } catch {
        /* ignore */
      }
    })

    es.onerror = () => {
      if (!cancelled) setConnectionLive(false)
    }

    return () => {
      cancelled = true
      es?.close()
    }
  }, [date, shift, addIncident, setIncidents, setKpis, setConnectionLive, showToasts])
}