import { PathLayer } from '@deck.gl/layers'
import { severityRgb } from '@/lib/risk'

export interface SeverityRow {
  corridor_id: number
  severity_index: number
  n_events: number
  share_elevated: number
  share_critical: number
}

/** Severity row joined to its real OSM road geometry for the PathLayer. */
export interface SeverityFeature extends SeverityRow {
  path: [number, number][]
}

/**
 * Corridors colored by ML severity_index on a PURPLE ramp — deliberately
 * distinct from the blue/red risk encoding so the two layers can coexist.
 * Joins severity rows to real road geometry by corridor_id; rows without
 * geometry are skipped (centroid fallback isn't meaningful for a corridor band).
 */
export function severityLayer(
  rows: SeverityRow[],
  geomById: Map<number, [number, number][]>,
) {
  const data: SeverityFeature[] = []
  for (const r of rows) {
    const path = geomById.get(r.corridor_id)
    if (path && path.length > 1) data.push({ ...r, path })
  }
  if (!data.length) return null

  return new PathLayer<SeverityFeature>({
    id: 'severity-roads',
    data,
    pickable: true,
    getPath: (d) => d.path,
    getColor: (d) => severityRgb(d.severity_index, 235),
    getWidth: (d) => 4 + d.severity_index * 8,
    widthUnits: 'pixels',
    widthMinPixels: 3,
    capRounded: true,
    jointRounded: true,
    updateTriggers: {
      getColor: data.map((d) => d.severity_index),
      getWidth: data.map((d) => d.severity_index),
    },
  })
}
