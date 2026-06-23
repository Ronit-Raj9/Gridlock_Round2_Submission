import { ScatterplotLayer } from '@deck.gl/layers'

/** Corridor network-criticality inputs (from /corridors betweenness fields). */
export interface CriticalityPoint {
  id: number
  name: string
  position: [number, number]
  /** Network betweenness centrality, ~0..0.43. */
  betweenness: number
  /** Distance to nearest bottleneck in km, ~0.46..7.03. */
  dist_bottleneck_km: number
}

/**
 * Network-criticality overlay: an amber halo whose radius scales with
 * betweenness centrality (more "load-bearing" corridors glow larger), plus a
 * red ring marker on corridors within 2km of a bottleneck (choke-point flag).
 */
export function criticalityLayers(points: CriticalityPoint[]) {
  const data = points.filter(
    (p) => Number.isFinite(p.betweenness) && Number.isFinite(p.position?.[0]),
  )
  if (!data.length) return []

  const chokes = data.filter((p) => p.dist_bottleneck_km < 2)

  const layers = [
    new ScatterplotLayer<CriticalityPoint>({
      id: 'criticality-halo',
      data,
      pickable: true,
      getPosition: (d) => d.position,
      // Betweenness 0..0.43 → halo grows with network importance.
      getRadius: (d) => 200 + (d.betweenness / 0.43) * 900,
      radiusMinPixels: 8,
      radiusMaxPixels: 64,
      getFillColor: (d) => {
        const a = Math.round(30 + (d.betweenness / 0.43) * 70)
        return [245, 158, 11, a]
      },
      updateTriggers: {
        getRadius: data.map((d) => d.betweenness),
        getFillColor: data.map((d) => d.betweenness),
      },
    }),
  ]

  if (chokes.length) {
    layers.push(
      new ScatterplotLayer<CriticalityPoint>({
        id: 'criticality-chokes',
        data: chokes,
        pickable: true,
        stroked: true,
        filled: false,
        getPosition: (d) => d.position,
        getRadius: 240,
        radiusMinPixels: 7,
        radiusMaxPixels: 18,
        getLineColor: [207, 32, 47, 235],
        lineWidthMinPixels: 2.5,
      }),
    )
  }

  return layers
}
