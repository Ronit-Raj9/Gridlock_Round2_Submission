import { create } from 'zustand'
import { BENGALURU_CENTER } from '@/config/constants'
import type { MapLayer } from '@/types/voice'

type LayerKey = keyof MapState['layers']

/** ML overlay layers owned by the map (severity / clearance / criticality). */
export type MlLayer = 'severity' | 'clearance' | 'criticality'

interface MapState {
  longitude: number
  latitude: number
  zoom: number
  layers: Record<MapLayer | MlLayer, boolean>
  frameHour: number
  setViewport: (v: Partial<Pick<MapState, 'longitude' | 'latitude' | 'zoom'>>) => void
  toggleLayer: (layer: LayerKey) => void
  setLayer: (layer: MapLayer, visible: boolean) => void
  setFrameHour: (hour: number) => void
}

export const useMapStore = create<MapState>((set) => ({
  longitude: BENGALURU_CENTER.lon,
  latitude: BENGALURU_CENTER.lat,
  zoom: 11,
  layers: {
    risk: true,
    units: true,
    incidents: true,
    diversions: false,
    hoysala: false,
    // ML overlays — opt-in, off by default.
    severity: false,
    clearance: false,
    criticality: false,
  },
  frameHour: 14,
  setViewport: (v) =>
    set((s) => {
      const lon = v.longitude ?? s.longitude
      const lat = v.latitude ?? s.latitude
      const zoom = v.zoom ?? s.zoom
      if (lon === s.longitude && lat === s.latitude && zoom === s.zoom) return s
      return { longitude: lon, latitude: lat, zoom }
    }),
  toggleLayer: (layer) =>
    set((s) => ({ layers: { ...s.layers, [layer]: !s.layers[layer] } })),
  setLayer: (layer, visible) =>
    set((s) => {
      if (s.layers[layer] === visible) return s
      return { layers: { ...s.layers, [layer]: visible } }
    }),
  setFrameHour: (frameHour) => set({ frameHour }),
}))
