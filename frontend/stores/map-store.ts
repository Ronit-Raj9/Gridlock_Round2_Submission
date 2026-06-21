import { create } from 'zustand'
import { BENGALURU_CENTER } from '@/config/constants'

interface MapState {
  longitude: number
  latitude: number
  zoom: number
  layers: { risk: boolean; units: boolean; incidents: boolean; diversions: boolean; hoysala: boolean }
  frameHour: number
  playing: boolean
  setViewport: (v: Partial<Pick<MapState, 'longitude' | 'latitude' | 'zoom'>>) => void
  toggleLayer: (layer: keyof MapState['layers']) => void
  setFrameHour: (hour: number) => void
  setPlaying: (playing: boolean) => void
}

export const useMapStore = create<MapState>((set) => ({
  longitude: BENGALURU_CENTER.lon,
  latitude: BENGALURU_CENTER.lat,
  zoom: 11,
  layers: { risk: true, units: true, incidents: true, diversions: false, hoysala: false },
  frameHour: 14,
  playing: false,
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
  setFrameHour: (frameHour) => set({ frameHour }),
  setPlaying: (playing) => set({ playing }),
}))