import type { StyleSpecification } from 'maplibre-gl'

/**
 * PRIMARY: Carto "light_all" RASTER tiles — same clean light look as Positron,
 * but a single reliable tile endpoint (no vector style.json + sprite + glyph +
 * vector-tile chain that silently blanks on CDN rate-limits). Light = matches the
 * Coinbase UI. Free, no key. deck.gl risk roads/units render on top.
 */
export const CARTO_LIGHT_RASTER: StyleSpecification = {
  version: 8,
  sources: {
    carto: {
      type: 'raster',
      tiles: [
        'https://a.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
        'https://b.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
        'https://c.basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png',
      ],
      tileSize: 256,
      attribution: '© OpenStreetMap © CARTO',
    },
  },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#F2F4F6' } },
    { id: 'carto', type: 'raster', source: 'carto', minzoom: 0, maxzoom: 20 },
  ],
}

/** Fallback: OSM raster (busier, but bulletproof if Carto is down). */
export const OSM_RASTER_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    osm: {
      type: 'raster',
      tiles: ['https://tile.openstreetmap.org/{z}/{x}/{y}.png'],
      tileSize: 256,
      attribution: '© OpenStreetMap contributors',
    },
  },
  layers: [
    { id: 'bg', type: 'background', paint: { 'background-color': '#F2F4F6' } },
    { id: 'osm-raster', type: 'raster', source: 'osm', minzoom: 0, maxzoom: 19 },
  ],
}

/** Last resort — deck.gl overlays still render on a neutral canvas (offline). */
export const SOLID_FALLBACK_STYLE: StyleSpecification = {
  version: 8,
  sources: {},
  layers: [{ id: 'background', type: 'background', paint: { 'background-color': '#E8ECF0' } }],
}

export type BasemapId = 'carto' | 'osm' | 'solid'

export const BASEMAP_LABELS: Record<BasemapId, string> = {
  carto: 'Carto Light',
  osm: 'OpenStreetMap',
  solid: 'Offline canvas',
}

/** Ordered fallback chain — never leaves the map blank. */
export function basemapChain(): Array<{ id: BasemapId; style: string | StyleSpecification }> {
  return [
    { id: 'carto', style: CARTO_LIGHT_RASTER },
    { id: 'osm', style: OSM_RASTER_STYLE },
    { id: 'solid', style: SOLID_FALLBACK_STYLE },
  ]
}

/** Primary basemap for new MapLibre instances. */
export function mapStyle(): string | StyleSpecification {
  return CARTO_LIGHT_RASTER
}
