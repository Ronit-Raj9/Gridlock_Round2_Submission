'use client'

import { usePathname } from 'next/navigation'
import { useMemo } from 'react'
import { useAlertStore } from '@/stores/alert-store'
import { useKpiStore } from '@/stores/kpi-store'
import { useMapStore } from '@/stores/map-store'
import { useReplayStore } from '@/stores/replay-store'
import { useUiStore } from '@/stores/ui-store'
import type { LiveKpis, UiSnapshot } from '@/types/voice'

function buildLiveKpis(kpi: {
  coverage_pct: number | null
  exp_resp_min: number | null
  units: number | null
  open_incidents: number | null
}): LiveKpis {
  return {
    coverage_pct: kpi.coverage_pct,
    exp_resp_min: kpi.exp_resp_min,
    units: kpi.units,
    open_incidents: kpi.open_incidents,
  }
}

function activeIncidentIds(
  incidents: { id: string; acked: boolean }[],
  dismissed: Set<string>,
): string[] {
  return incidents.filter((i) => !i.acked && !dismissed.has(i.id)).map((i) => i.id)
}

/** Non-hook snapshot builder for voice orb / executor (reads Zustand getState). */
export function getUiSnapshot(pathname?: string): UiSnapshot {
  const ui = useUiStore.getState()
  const map = useMapStore.getState()
  const kpi = useKpiStore.getState()
  const alert = useAlertStore.getState()
  const replay = useReplayStore.getState()

  const path =
    pathname ?? (typeof window !== 'undefined' ? window.location.pathname : '/')

  return {
    pathname: path,
    date: ui.date,
    shift: ui.shift,
    drawer: ui.drawer,
    drawer_open: ui.drawerOpen,
    selected_corridor: ui.selectedCorridor,
    selected_incident: ui.selectedIncident,
    map: {
      lon: map.longitude,
      lat: map.latitude,
      zoom: map.zoom,
      frame_hour: map.frameHour,
      layers: { ...map.layers },
    },
    connection_live: ui.connectionLive,
    replay_clock_t:
      replay.replay_clock_t != null
        ? new Date(replay.replay_clock_t).toISOString()
        : null,
    playing: replay.playing,
    speed: replay.speed,
    live_kpis: buildLiveKpis(kpi),
    active_incident_ids: activeIncidentIds(alert.incidents, alert.dismissed),
  }
}

/** Layer A hook — compact UI + replay snapshot for voice turns. */
export function useVoiceContext(): UiSnapshot {
  const pathname = usePathname()

  const date = useUiStore((s) => s.date)
  const shift = useUiStore((s) => s.shift)
  const drawer = useUiStore((s) => s.drawer)
  const drawerOpen = useUiStore((s) => s.drawerOpen)
  const selectedCorridor = useUiStore((s) => s.selectedCorridor)
  const selectedIncident = useUiStore((s) => s.selectedIncident)
  const connectionLive = useUiStore((s) => s.connectionLive)

  const longitude = useMapStore((s) => s.longitude)
  const latitude = useMapStore((s) => s.latitude)
  const zoom = useMapStore((s) => s.zoom)
  const frameHour = useMapStore((s) => s.frameHour)
  const layers = useMapStore((s) => s.layers)

  const coverage_pct = useKpiStore((s) => s.coverage_pct)
  const exp_resp_min = useKpiStore((s) => s.exp_resp_min)
  const units = useKpiStore((s) => s.units)
  const open_incidents = useKpiStore((s) => s.open_incidents)

  const incidents = useAlertStore((s) => s.incidents)
  const dismissed = useAlertStore((s) => s.dismissed)

  const replay_clock_t = useReplayStore((s) => s.replay_clock_t)
  const playing = useReplayStore((s) => s.playing)
  const speed = useReplayStore((s) => s.speed)

  return useMemo(
    () => ({
      pathname,
      date,
      shift,
      drawer,
      drawer_open: drawerOpen,
      selected_corridor: selectedCorridor,
      selected_incident: selectedIncident,
      map: {
        lon: longitude,
        lat: latitude,
        zoom,
        frame_hour: frameHour,
        layers: { ...layers },
      },
      connection_live: connectionLive,
      replay_clock_t:
        replay_clock_t != null ? new Date(replay_clock_t).toISOString() : null,
      playing,
      speed,
      live_kpis: buildLiveKpis({ coverage_pct, exp_resp_min, units, open_incidents }),
      active_incident_ids: activeIncidentIds(incidents, dismissed),
    }),
    [
      pathname,
      date,
      shift,
      drawer,
      drawerOpen,
      selectedCorridor,
      selectedIncident,
      longitude,
      latitude,
      zoom,
      frameHour,
      layers,
      connectionLive,
      replay_clock_t,
      playing,
      speed,
      coverage_pct,
      exp_resp_min,
      units,
      open_incidents,
      incidents,
      dismissed,
    ],
  )
}