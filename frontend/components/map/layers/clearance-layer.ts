import { PathLayer, TextLayer } from '@deck.gl/layers'
import { clearanceWidth } from '@/lib/risk'

export interface ClearanceRow {
  corridor_id: number
  exp_clearance_min: number
  n_events: number
}

interface ClearanceFeature extends ClearanceRow {
  path: [number, number][]
  /** Midpoint of the road for the label anchor. */
  mid: [number, number]
}

/** Slate ramp keyed to expected clearance minutes (faster → lighter). */
function clearanceRgb(min: number, alpha = 230): [number, number, number, number] {
  const t = Math.max(0, Math.min(1, min / 60))
  const r = Math.round(120 + 75 * t)
  const g = Math.round(130 - 70 * t)
  const b = Math.round(150 - 90 * t)
  return [r, g, b, alpha]
}

/**
 * Corridors drawn with road WIDTH proportional to expected clearance time, plus
 * a minute label at the road midpoint. Longer-to-clear corridors read as thicker
 * + darker. Joins on corridor_id to real geometry.
 */
export function clearanceLayers(
  rows: ClearanceRow[],
  geomById: Map<number, [number, number][]>,
) {
  const data: ClearanceFeature[] = []
  for (const r of rows) {
    const path = geomById.get(r.corridor_id)
    if (path && path.length > 1) {
      data.push({ ...r, path, mid: path[Math.floor(path.length / 2)] })
    }
  }
  if (!data.length) return []

  return [
    new PathLayer<ClearanceFeature>({
      id: 'clearance-roads',
      data,
      pickable: true,
      getPath: (d) => d.path,
      getColor: (d) => clearanceRgb(d.exp_clearance_min, 230),
      getWidth: (d) => clearanceWidth(d.exp_clearance_min),
      widthUnits: 'pixels',
      widthMinPixels: 3,
      capRounded: true,
      jointRounded: true,
      updateTriggers: {
        getColor: data.map((d) => d.exp_clearance_min),
        getWidth: data.map((d) => d.exp_clearance_min),
      },
    }),
    new TextLayer<ClearanceFeature>({
      id: 'clearance-labels',
      data,
      pickable: false,
      getPosition: (d) => d.mid,
      getText: (d) => `${Math.round(d.exp_clearance_min)}m`,
      getSize: 11,
      getColor: [10, 11, 13, 235],
      getPixelOffset: [0, -14],
      fontFamily: "'General Sans', system-ui, sans-serif",
      fontWeight: 600,
      outlineWidth: 2,
      outlineColor: [255, 255, 255, 255],
      fontSettings: { sdf: true },
      getTextAnchor: 'middle',
      getAlignmentBaseline: 'bottom',
    }),
  ]
}
