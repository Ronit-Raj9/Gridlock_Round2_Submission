'use client'

import { useEffect, useRef } from 'react'
import { toast } from 'sonner'
import type { ForecastRow, Incident, LiveEvent } from '@/types/api'
import type { ReplayEvent } from '@/lib/replay'
import { useAlertStore } from '@/stores/alert-store'
import { useUiStore } from '@/stores/ui-store'

/** lambda_upper at/above which the forecast pre-warns "congestion forming". */
const FORECAST_THRESHOLD = 6
/** Sim-minutes an active event may run before we escalate its tier. */
const ESCALATE_AFTER_MIN = 45
/** Dedup window (sim-ms) per corridor+tier+kind so the banner never spams. */
const DEDUP_MS = 20 * 60_000

type AlertKind = 'arrival' | 'forecast' | 'escalation'

function tierFromForecast(lambda: number): Incident['tier'] {
  if (lambda >= 8) return 'critical'
  if (lambda >= 6) return 'high'
  return 'watch'
}

function escalate(tier: LiveEvent['tier']): Incident['tier'] {
  if (tier === 'high') return 'critical'
  if (tier === 'watch') return 'high'
  return 'critical'
}

interface Params {
  /** Per-frame replay state at the current clock tick (from deriveReplay). */
  frame: ReplayEvent[]
  /** Current clock position, epoch ms. */
  t: number
  /** Real /forecast rows for the active shift (proactive trigger). */
  forecast: ForecastRow[]
  /** True once the clock has entered the active shift window. */
  shiftActive: boolean
  /** Suppress toasts (e.g. when paused at start). Banner still records. */
  enabled?: boolean
}

/**
 * Fires the three live-replay alert triggers as the clock crosses them and
 * pushes them into the shared alert-store (banner + toast queue). Dedups per
 * corridor+tier+kind within a sim-time window so each beat fires once.
 *
 *   1. arrival    — a real event becomes active (esp. road-closure / crit-high)
 *   2. forecast   — /forecast flags a corridor over threshold for this shift
 *   3. escalation — an active event runs unresolved past ESCALATE_AFTER_MIN
 */
export function useReplayAlerts({ frame, t, forecast, shiftActive, enabled = true }: Params) {
  const addIncident = useAlertStore((s) => s.addIncident)
  // key = `${kind}:${corridor}:${tier}` → last fire time (sim ms)
  const firedRef = useRef<Map<string, number>>(new Map())

  const push = (
    kind: AlertKind,
    corridor: number,
    tier: Incident['tier'],
    inc: Incident,
    toastTitle: string,
    toastDesc: string,
  ) => {
    if (!Number.isFinite(t)) return
    const key = `${kind}:${corridor}:${tier}`
    const last = firedRef.current.get(key)
    if (last != null && t - last < DEDUP_MS) return
    firedRef.current.set(key, t)
    addIncident(inc)
    if (enabled) {
      toast(toastTitle, {
        description: toastDesc,
        action: { label: 'View', onClick: () => useUiStore.getState().setDrawer('incidents') },
      })
    }
  }

  // Trigger 1 + 3: per-event arrival and escalation, recomputed each frame.
  useEffect(() => {
    for (const e of frame) {
      const corridor = e.corridor_id ?? -1

      // 1 — arrival: event just became active this beat.
      if (e.active && e.justArrived) {
        const closure = e.requires_road_closure
        push(
          'arrival',
          corridor,
          e.tier,
          {
            id: `ev-${e.id}`,
            corridor,
            corridor_name: e.corridor_name,
            type: closure ? `${e.type} · road closure` : e.type,
            tier: e.tier,
            ts: e.ts_start,
            risk: null,
            acked: false,
          },
          closure ? `Road closure — ${e.corridor_name}` : `${e.type} — ${e.corridor_name}`,
          `${e.tier.toUpperCase()} · ASTraM event live${e.junction ? ` · ${e.junction}` : ''}`,
        )
      }

      // 3 — escalation: still active and aged past the threshold.
      if (e.active && (e.ageMin >= ESCALATE_AFTER_MIN || e.priority === 'high')) {
        const tier = escalate(e.tier)
        if (tier !== e.tier || e.priority === 'high') {
          push(
            'escalation',
            corridor,
            tier,
            {
              id: `esc-${e.id}`,
              corridor,
              corridor_name: e.corridor_name,
              type: `Escalated — ${e.type}`,
              tier,
              ts: new Date(t).toISOString(),
              risk: null,
              acked: false,
            },
            `Escalation — ${e.corridor_name}`,
            `Unresolved ${Math.round(e.ageMin)} min → ${tier.toUpperCase()}`,
          )
        }
      }
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- push is stable enough; frame drives it
  }, [frame])

  // Trigger 2: proactive forecast warning once the clock enters the shift.
  useEffect(() => {
    if (!shiftActive) return
    for (const f of forecast) {
      if (!Number.isFinite(f.lambda_upper) || f.lambda_upper < FORECAST_THRESHOLD) continue
      const tier = tierFromForecast(f.lambda_upper)
      push(
        'forecast',
        f.corridor_id,
        tier,
        {
          id: `fc-${f.corridor_id}`,
          corridor: f.corridor_id,
          corridor_name: `Corridor ${f.corridor_id}`,
          type: 'Congestion forming — pre-position',
          tier,
          ts: new Date(t).toISOString(),
          risk: f.lambda_upper,
          acked: false,
        },
        'Congestion forming — pre-position',
        `Forecast λ↑ ${f.lambda_upper.toFixed(1)} on C${f.corridor_id} · proactive`,
      )
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- intentionally keyed on shift entry
  }, [shiftActive, forecast])
}
