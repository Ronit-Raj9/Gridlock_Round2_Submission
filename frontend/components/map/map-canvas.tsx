'use client'

import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { MapboxOverlay } from '@deck.gl/mapbox'
import { ArcLayer, LineLayer, PathLayer, ScatterplotLayer, TextLayer } from '@deck.gl/layers'
import type { PickingInfo } from '@deck.gl/core'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import type { Corridor, DivertRes, ForecastRow, Incident } from '@/types/api'
import type { ReplayEvent } from '@/lib/replay'
import { api } from '@/lib/api/client'
import { BENGALURU_CENTER } from '@/config/constants'
import { BASEMAP_LABELS, basemapChain, type BasemapId } from '@/lib/map-style'
import { riskColor, riskLabel, riskRgb } from '@/lib/risk'
import { formatTime } from '@/lib/format'
import { cn } from '@/lib/utils'
import { useMapStore } from '@/stores/map-store'
import { useUiStore } from '@/stores/ui-store'
import { ModelPanel } from '@/components/model-panel'
import { severityLayer, type SeverityRow } from '@/components/map/layers/severity-layer'
import { clearanceLayers, type ClearanceRow } from '@/components/map/layers/clearance-layer'
import { criticalityLayers, type CriticalityPoint } from '@/components/map/layers/criticality-layer'

interface MapCanvasProps {
  corridors: Corridor[]
  /** Real forecast rows for tooltip (lambda_point, lambda_upper, conf). */
  forecast?: ForecastRow[]
  /** Per-corridor action "why" drivers from /actions. */
  driversByCorridor?: Map<number, string[]>
  placement?: Record<string, number>
  incidents?: Incident[]
  /** Active real ASTraM events at the current replay clock tick. */
  liveEvents?: ReplayEvent[]
  /** Drives the live-event pulse phase (0→1); from the page rAF. */
  livePulse?: number
  diversion?: DivertRes | null
  date?: string
  shift?: number
  className?: string
  /** Fly map to this corridor once the basemap is ready (detail pages). */
  focusCorridorId?: number
  onCorridorClick?: (id: number) => void
}

interface RiskPoint {
  id: number
  name: string
  zone: string | null
  position: [number, number]
  lambda_upper: number
  /** Real OSM road geometry for this corridor; undefined → fall back to circle. */
  path?: [number, number][]
}

interface CorridorGeoFeature {
  type: 'Feature'
  properties: { corridor_id: number; name?: string; zone?: string; src?: string }
  geometry: { type: 'LineString'; coordinates: [number, number][] }
}

interface CorridorGeoJson {
  type: 'FeatureCollection'
  features: CorridorGeoFeature[]
}

type HoverState =
  | { kind: 'corridor'; x: number; y: number; corridor: RiskPoint }
  | { kind: 'incident'; x: number; y: number; incident: Incident & { position: [number, number] } }
  | { kind: 'event'; x: number; y: number; event: ReplayEvent }
  | null

const FALLBACK_DRIVERS = ['recent-incident momentum', 'spatial spillover']

/** Tier → RGBA for the live-event symbols (red / orange / blue). */
function eventRgb(tier: ReplayEvent['tier'], alpha = 230): [number, number, number, number] {
  if (tier === 'critical') return [207, 32, 47, alpha]
  if (tier === 'high') return [237, 112, 47, alpha]
  return [0, 82, 255, alpha]
}

export function MapCanvas({
  corridors,
  forecast = [],
  driversByCorridor,
  placement = {},
  incidents = [],
  liveEvents = [],
  livePulse = 0,
  diversion,
  date,
  shift,
  className = '',
  focusCorridorId,
  onCorridorClick,
}: MapCanvasProps) {
  const wrapperRef = useRef<HTMLDivElement>(null)
  const mapRef = useRef<HTMLDivElement>(null)
  const mapInstance = useRef<maplibregl.Map | null>(null)
  const overlayRef = useRef<MapboxOverlay | null>(null)
  const fallbackIndexRef = useRef(0)
  const { layers, setViewport, toggleLayer } = useMapStore()
  const setSelectedCorridor = useUiStore((s) => s.setSelectedCorridor)
  const setSelectedIncident = useUiStore((s) => s.setSelectedIncident)
  const setDrawer = useUiStore((s) => s.setDrawer)
  const [hover, setHover] = useState<HoverState>(null)
  const [mapReady, setMapReady] = useState(false)
  const [basemap, setBasemap] = useState<BasemapId | 'loading'>('loading')
  const [reduceMotion, setReduceMotion] = useState(true)
  const [pulse, setPulse] = useState(0)
  const [selectedEvent, setSelectedEvent] = useState<ReplayEvent | null>(null)

  // Keep the open detail card in sync with the latest replay frame; close it
  // once the underlying event resolves so stale cards never linger.
  useEffect(() => {
    if (!selectedEvent) return
    const fresh = liveEvents.find((e) => e.id === selectedEvent.id)
    if (!fresh) setSelectedEvent(null)
    else if (fresh !== selectedEvent) setSelectedEvent(fresh)
  }, [liveEvents, selectedEvent])

  const { data: hoysalaUnits = [] } = useQuery({
    queryKey: ['hoysala-units'],
    queryFn: api.hoysalaUnits,
    enabled: layers.hoysala,
    staleTime: 60_000,
  })

  // ML overlay data — fetched lazily only when the matching layer is on.
  // api.severity()/api.clearanceList() are provided by the data agent; cast
  // keeps this typed without depending on the (separately-owned) client types.
  const mlApi = api as unknown as {
    severity?: () => Promise<SeverityRow[]>
    clearanceList?: () => Promise<ClearanceRow[]>
  }
  const { data: severityRows = [] } = useQuery<SeverityRow[]>({
    queryKey: ['severity'],
    queryFn: () => mlApi.severity?.() ?? Promise.resolve([]),
    enabled: layers.severity && typeof mlApi.severity === 'function',
    staleTime: 60_000,
  })
  const { data: clearanceRows = [] } = useQuery<ClearanceRow[]>({
    queryKey: ['clearance-list'],
    queryFn: () => mlApi.clearanceList?.() ?? Promise.resolve([]),
    enabled: layers.clearance && typeof mlApi.clearanceList === 'function',
    staleTime: 60_000,
  })

  /** Network-criticality points built from corridor betweenness fields. */
  const criticalityPoints = useMemo<CriticalityPoint[]>(() => {
    return corridors
      .filter((c) => Number.isFinite(c.lat) && Number.isFinite(c.lon))
      .map((c) => {
        const x = c as Corridor & { betweenness?: number; dist_bottleneck_km?: number }
        return {
          id: c.id,
          name: c.name,
          position: [c.lon, c.lat] as [number, number],
          betweenness: x.betweenness ?? 0,
          dist_bottleneck_km: x.dist_bottleneck_km ?? Infinity,
        }
      })
      .filter((p) => p.betweenness > 0 || p.dist_bottleneck_km < 2)
  }, [corridors])

  /** Real OSM road LineStrings per corridor (static file → cache forever). */
  const { data: corridorGeo } = useQuery<CorridorGeoJson>({
    queryKey: ['corridor-geom'],
    queryFn: () => fetch('/corridors.geojson').then((r) => r.json()),
    staleTime: Infinity,
  })

  /** corridor_id → road coordinates, for the PathLayer + per-corridor fallback. */
  const geomById = useMemo(() => {
    const m = new Map<number, [number, number][]>()
    for (const f of corridorGeo?.features ?? []) {
      const coords = f?.geometry?.coordinates
      if (f?.properties?.corridor_id != null && Array.isArray(coords) && coords.length > 1) {
        m.set(f.properties.corridor_id, coords)
      }
    }
    return m
  }, [corridorGeo])

  /** Real forecast indexed by corridor for O(1) tooltip + radius lookups. */
  const forecastById = useMemo(() => {
    const m = new Map<number, ForecastRow>()
    for (const f of forecast) m.set(f.corridor_id, f)
    return m
  }, [forecast])

  const corridorById = useMemo(() => new Map(corridors.map((c) => [c.id, c])), [corridors])

  /** Risk symbols joined to REAL OSM road geometry (fall back to centroid where absent). */
  const riskPoints = useMemo<RiskPoint[]>(
    () =>
      corridors
        .filter((c) => Number.isFinite(c.lat) && Number.isFinite(c.lon))
        .map((c) => ({
          id: c.id,
          name: c.name,
          zone: c.zone,
          position: [c.lon, c.lat] as [number, number],
          lambda_upper: forecastById.get(c.id)?.lambda_upper ?? 0,
          path: geomById.get(c.id),
        })),
    [corridors, forecastById, geomById],
  )

  /** Respect prefers-reduced-motion; only animate the critical halo when allowed. */
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return
    const mq = window.matchMedia('(prefers-reduced-motion: reduce)')
    const apply = () => setReduceMotion(mq.matches)
    apply()
    mq.addEventListener('change', apply)
    return () => mq.removeEventListener('change', apply)
  }, [])

  const hasCritical = useMemo(() => riskPoints.some((p) => p.lambda_upper >= 6), [riskPoints])

  useEffect(() => {
    if (reduceMotion || !hasCritical || !layers.risk) return
    let raf = 0
    const tick = () => {
      setPulse((Date.now() % 1600) / 1600)
      raf = requestAnimationFrame(tick)
    }
    raf = requestAnimationFrame(tick)
    return () => cancelAnimationFrame(raf)
  }, [reduceMotion, hasCritical, layers.risk])

  const deckLayers = useMemo(() => {
    const result = []

    if (layers.risk && riskPoints.length) {
      // Soft halo under every corridor — critical ones breathe (when motion allowed).
      result.push(
        new ScatterplotLayer<RiskPoint>({
          id: 'risk-halo',
          data: riskPoints,
          pickable: false,
          getPosition: (d) => d.position,
          getRadius: (d) => {
            const base = 220 + d.lambda_upper * 90
            const isCrit = d.lambda_upper >= 6
            const grow = isCrit && !reduceMotion ? 1 + 0.35 * Math.sin(pulse * Math.PI * 2) : 1
            return base * 1.7 * grow
          },
          radiusMinPixels: 10,
          radiusMaxPixels: 60,
          getFillColor: (d) => riskRgb(d.lambda_upper, d.lambda_upper >= 6 ? 60 : 28),
          updateTriggers: { getRadius: [pulse, reduceMotion] },
        }),
      )
      const openCorridor = (info: PickingInfo) => {
        const obj = info.object as RiskPoint | undefined
        if (obj) {
          setSelectedCorridor(obj.id)
          setDrawer('detail')
          onCorridorClick?.(obj.id)
        }
      }
      // PRIMARY risk encoding: real OSM road lines, colored + sized by upper-bound λ.
      const roadPoints = riskPoints.filter((d): d is RiskPoint & { path: [number, number][] } =>
        Array.isArray(d.path),
      )
      if (roadPoints.length) {
        result.push(
          new PathLayer<RiskPoint & { path: [number, number][] }>({
            id: 'risk-roads',
            data: roadPoints,
            pickable: true,
            getPath: (d) => d.path,
            getColor: (d) => riskRgb(d.lambda_upper, 235),
            getWidth: (d) => 4 + d.lambda_upper * 0.9,
            widthUnits: 'pixels',
            widthMinPixels: 3,
            capRounded: true,
            jointRounded: true,
            onClick: openCorridor,
            updateTriggers: {
              getColor: riskPoints.map((d) => d.lambda_upper),
              getWidth: riskPoints.map((d) => d.lambda_upper),
            },
          }),
        )
      }
      // Small center dot at the real centroid: click target + fallback when a
      // corridor has no road geometry (or it hasn't loaded yet) → nothing disappears.
      result.push(
        new ScatterplotLayer<RiskPoint>({
          id: 'risk-corridors',
          data: riskPoints,
          pickable: true,
          stroked: true,
          getPosition: (d) => d.position,
          // No geometry → keep the full graduated circle as the fallback symbol.
          getRadius: (d) => (d.path ? 70 : 160 + d.lambda_upper * 70),
          radiusMinPixels: 4,
          radiusMaxPixels: 26,
          getFillColor: (d) => riskRgb(d.lambda_upper, 235),
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 1.5,
          onClick: openCorridor,
          updateTriggers: {
            getRadius: riskPoints.map((d) => `${d.path ? 1 : 0}:${d.lambda_upper}`),
            getFillColor: riskPoints.map((d) => d.lambda_upper),
          },
        }),
      )
      // Corridor names — dark, slightly offset, collision-safe.
      result.push(
        new TextLayer<RiskPoint>({
          id: 'risk-labels',
          data: riskPoints,
          pickable: false,
          getPosition: (d) => d.position,
          getText: (d) => d.name,
          getSize: 11,
          getColor: [10, 11, 13, 235],
          getPixelOffset: [0, -18],
          fontFamily: "'General Sans', system-ui, sans-serif",
          fontWeight: 600,
          outlineWidth: 2,
          outlineColor: [255, 255, 255, 255],
          fontSettings: { sdf: true },
          getTextAnchor: 'middle',
          getAlignmentBaseline: 'bottom',
        }),
      )
    }

    if (layers.units) {
      const unitData = corridors
        .filter((c) => (placement[String(c.id)] ?? 0) > 0)
        .map((c) => ({
          ...c,
          count: placement[String(c.id)] ?? 0,
          position: [c.lon, c.lat] as [number, number],
        }))
      if (unitData.length) {
        result.push(
          new ScatterplotLayer({
            id: 'units',
            data: unitData,
            pickable: true,
            getPosition: (d) => d.position,
            getRadius: (d) => 80 + d.count * 40,
            radiusMinPixels: 6,
            radiusMaxPixels: 18,
            getFillColor: [0, 82, 255, 200],
            getLineColor: [255, 255, 255, 255],
            lineWidthMinPixels: 2,
          }),
        )
      }
    }

    if (layers.incidents && incidents.length) {
      const incidentData = incidents.map((i) => {
        const c = corridorById.get(i.corridor)
        return { ...i, position: [c?.lon ?? 77.59, c?.lat ?? 12.97] as [number, number] }
      })
      result.push(
        new ScatterplotLayer({
          id: 'incidents',
          data: incidentData,
          pickable: true,
          getPosition: (d) => d.position,
          getRadius: (d) => (d.tier === 'critical' ? 220 : 160),
          radiusMinPixels: 5,
          radiusMaxPixels: 14,
          stroked: true,
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 1.5,
          getFillColor: (d) =>
            d.tier === 'critical' ? [207, 32, 47, 230] : d.tier === 'high' ? [237, 112, 47, 220] : [0, 82, 255, 200],
          onClick: (info) => {
            const obj = info.object as (Incident & { position: [number, number] }) | undefined
            if (obj) {
              setSelectedIncident(obj.id)
              setDrawer('incidents')
            }
          },
        }),
      )
    }

    // LIVE replay events — real ASTraM incidents at their real [lon,lat], shown
    // only while active. Additive over the corridor-risk layers; never replaces
    // them. Pulse on arrival, fade as the event nears resolve, click → card.
    if (incidents != null && liveEvents.length) {
      const evtPoints = liveEvents.filter(
        (e) => Number.isFinite(e.lon) && Number.isFinite(e.lat),
      )
      // Directional segment from origin → end coords when present (e.g. a stretch
      // of road affected), drawn under the point so the dot sits on the origin.
      const segs = evtPoints.filter(
        (e) => Number.isFinite(e.end_lon ?? NaN) && Number.isFinite(e.end_lat ?? NaN),
      )
      if (segs.length) {
        result.push(
          new LineLayer<ReplayEvent>({
            id: 'live-event-segments',
            data: segs,
            pickable: false,
            getSourcePosition: (d) => [d.lon, d.lat],
            getTargetPosition: (d) => [d.end_lon as number, d.end_lat as number],
            getColor: (d) => eventRgb(d.tier, 200),
            getWidth: 4,
            widthMinPixels: 2,
            widthUnits: 'pixels',
            updateTriggers: { getColor: segs.map((d) => d.tier) },
          }),
        )
      }
      // Road-closure arcs — a lifted arc flags "this corridor is shut".
      const closures = evtPoints.filter(
        (e) =>
          e.requires_road_closure &&
          Number.isFinite(e.end_lon ?? NaN) &&
          Number.isFinite(e.end_lat ?? NaN),
      )
      if (closures.length) {
        result.push(
          new ArcLayer<ReplayEvent>({
            id: 'live-event-closures',
            data: closures,
            pickable: false,
            getSourcePosition: (d) => [d.lon, d.lat],
            getTargetPosition: (d) => [d.end_lon as number, d.end_lat as number],
            getSourceColor: [207, 32, 47, 230],
            getTargetColor: [207, 32, 47, 120],
            getWidth: 3,
            getHeight: 0.5,
          }),
        )
      }
      // Pulsing halo for just-arrived events (when motion is allowed).
      const fresh = evtPoints.filter((e) => e.justArrived)
      if (fresh.length && !reduceMotion) {
        result.push(
          new ScatterplotLayer<ReplayEvent>({
            id: 'live-event-pulse',
            data: fresh,
            pickable: false,
            getPosition: (d) => [d.lon, d.lat],
            getRadius: () => 260 * (1 + 0.6 * Math.sin(livePulse * Math.PI * 2)),
            radiusMinPixels: 8,
            radiusMaxPixels: 48,
            getFillColor: (d) => eventRgb(d.tier, 70),
            updateTriggers: { getRadius: livePulse, getFillColor: fresh.map((d) => d.tier) },
          }),
        )
      }
      // The event marker itself — fades from solid → faint as it nears resolve.
      result.push(
        new ScatterplotLayer<ReplayEvent>({
          id: 'live-events',
          data: evtPoints,
          pickable: true,
          stroked: true,
          getPosition: (d) => [d.lon, d.lat],
          getRadius: (d) => (d.tier === 'critical' ? 230 : d.tier === 'high' ? 190 : 150),
          radiusMinPixels: 6,
          radiusMaxPixels: 16,
          getFillColor: (d) => {
            const span = Math.max(1, d.endMs - d.startMs)
            const remain = Math.max(0, Math.min(1, (d.endMs - (d.startMs + d.ageMin * 60_000)) / span))
            const alpha = Math.round(110 + 130 * remain) // 240 fresh → ~110 fading
            return eventRgb(d.tier, alpha)
          },
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 1.5,
          onClick: (info) => {
            const obj = info.object as ReplayEvent | undefined
            if (obj) setSelectedEvent(obj)
          },
          updateTriggers: {
            getFillColor: evtPoints.map((d) => `${d.tier}:${Math.round(d.ageMin)}`),
            getRadius: evtPoints.map((d) => d.tier),
          },
        }),
      )
    }

    if (layers.diversions && diversion) {
      const path =
        diversion.primary.length > 1
          ? diversion.primary
          : [diversion.closed_corridor, ...diversion.alt].filter((id, i, arr) => arr.indexOf(id) === i)
      const arcs: { source: number; target: number }[] = []
      for (let i = 0; i < path.length - 1; i++) {
        arcs.push({ source: path[i], target: path[i + 1] })
      }
      if (arcs.length) {
        result.push(
          new ArcLayer({
            id: 'diversions',
            data: arcs,
            getSourcePosition: (d) => {
              const c = corridorById.get(d.source)
              return [c?.lon ?? 0, c?.lat ?? 0]
            },
            getTargetPosition: (d) => {
              const c = corridorById.get(d.target)
              return [c?.lon ?? 0, c?.lat ?? 0]
            },
            getSourceColor: [207, 32, 47, 200],
            getTargetColor: [0, 82, 255, 200],
            getWidth: 3,
          }),
        )
      }
    }

    if (layers.hoysala && hoysalaUnits.length) {
      result.push(
        new ScatterplotLayer({
          id: 'hoysala-units',
          data: hoysalaUnits.map((u) => ({
            ...u,
            position: [u.lon, u.lat] as [number, number],
          })),
          pickable: true,
          getPosition: (d) => d.position,
          getRadius: () => 180,
          radiusMinPixels: 5,
          radiusMaxPixels: 12,
          getFillColor: (d) =>
            d.status === 'responding' || d.status === 'en_route'
              ? [237, 112, 47, 230]
              : [124, 58, 237, 220],
          getLineColor: [255, 255, 255, 255],
          lineWidthMinPixels: 2,
        }),
      )
    }

    // ML severity overlay — PURPLE corridor bands by severity_index.
    if (layers.severity && severityRows.length) {
      const l = severityLayer(severityRows, geomById)
      if (l) result.push(l)
    }

    // Expected-clearance overlay — road width + minute labels.
    if (layers.clearance && clearanceRows.length) {
      result.push(...clearanceLayers(clearanceRows, geomById))
    }

    // Network-criticality overlay — betweenness halos + bottleneck rings.
    if (layers.criticality && criticalityPoints.length) {
      result.push(...criticalityLayers(criticalityPoints))
    }

    return result
  }, [
    riskPoints,
    corridors,
    corridorById,
    placement,
    incidents,
    liveEvents,
    livePulse,
    diversion,
    layers,
    hoysalaUnits,
    severityRows,
    clearanceRows,
    criticalityPoints,
    geomById,
    pulse,
    reduceMotion,
    onCorridorClick,
    setDrawer,
    setSelectedCorridor,
    setSelectedIncident,
  ])

  const onHover = useMemo(
    () => (info: PickingInfo) => {
      if (!info.object || info.x == null || info.y == null) {
        setHover(null)
        return
      }
      if (info.layer?.id === 'risk-corridors' || info.layer?.id === 'risk-roads') {
        setHover({ kind: 'corridor', x: info.x, y: info.y, corridor: info.object as RiskPoint })
      } else if (info.layer?.id === 'live-events') {
        setHover({ kind: 'event', x: info.x, y: info.y, event: info.object as ReplayEvent })
      } else if (info.layer?.id === 'incidents') {
        setHover({
          kind: 'incident',
          x: info.x,
          y: info.y,
          incident: info.object as Incident & { position: [number, number] },
        })
      } else {
        setHover(null)
      }
    },
    [],
  )

  useEffect(() => {
    overlayRef.current?.setProps({
      layers: deckLayers,
      onHover,
      getCursor: ({ isDragging }) => (isDragging ? 'grabbing' : hover ? 'pointer' : 'grab'),
    })
  }, [deckLayers, hover, onHover])

  useEffect(() => {
    if (!mapReady || !mapInstance.current) return
    const map = mapInstance.current
    map.resize()
    const t1 = window.setTimeout(() => map.resize(), 120)
    const t2 = window.setTimeout(() => map.resize(), 400)
    return () => {
      window.clearTimeout(t1)
      window.clearTimeout(t2)
    }
  }, [mapReady, corridors.length, forecast.length])

  useEffect(() => {
    if (!mapReady || !mapInstance.current || focusCorridorId == null) return
    const target = corridorById.get(focusCorridorId)
    if (!target || !Number.isFinite(target.lat) || !Number.isFinite(target.lon)) return
    const map = mapInstance.current
    map.flyTo({ center: [target.lon, target.lat], zoom: 13.5, duration: 900 })
    setViewport({ longitude: target.lon, latitude: target.lat, zoom: 13.5 })
  }, [mapReady, focusCorridorId, corridorById, setViewport])

  useEffect(() => {
    const container = mapRef.current
    const wrapper = wrapperRef.current
    if (!container || !wrapper || mapInstance.current) return

    const chain = basemapChain()
    fallbackIndexRef.current = 0
    let cancelled = false
    let map: maplibregl.Map | null = null
    let ro: ResizeObserver | null = null
    let raf = 0

    const syncViewport = () => {
      if (!map) return
      const c = map.getCenter()
      setViewport({ longitude: c.lng, latitude: c.lat, zoom: map.getZoom() })
    }

    const markReady = (id: BasemapId) => {
      if (cancelled || !map) return
      map.resize()
      requestAnimationFrame(() => map?.resize())
      window.setTimeout(() => map?.resize(), 120)
      window.setTimeout(() => map?.resize(), 400)
      setBasemap(id)
      setMapReady(true)
      syncViewport()
    }

    const advanceFallback = () => {
      if (!map) return
      const next = fallbackIndexRef.current + 1
      if (next >= chain.length || cancelled) {
        if (!cancelled && fallbackIndexRef.current < chain.length) {
          markReady(chain[fallbackIndexRef.current].id)
        }
        return
      }
      fallbackIndexRef.current = next
      setMapReady(false)
      setBasemap('loading')
      map.setStyle(chain[next].style)
    }

    const mountMap = () => {
      if (cancelled || mapInstance.current) return
      const { width, height } = container.getBoundingClientRect()
      if (width < 32 || height < 32) {
        raf = requestAnimationFrame(mountMap)
        return
      }

      map = new maplibregl.Map({
        container,
        style: chain[0].style,
        center: [BENGALURU_CENTER.lon, BENGALURU_CENTER.lat],
        zoom: 11,
        attributionControl: {} as maplibregl.AttributionControlOptions,
      })
      mapInstance.current = map

      const overlay = new MapboxOverlay({ interleaved: false, layers: deckLayers })
      overlayRef.current = overlay
      map.addControl(overlay)

      map.on('load', () => {
        markReady(chain[fallbackIndexRef.current].id)
      })

      map.on('style.load', () => {
        if (cancelled || !map) return
        map.resize()
      })

      map.on('error', (e: maplibregl.ErrorEvent & { sourceId?: string }) => {
        if (cancelled || !map || map.isStyleLoaded()) return
        if (e.sourceId) return
        advanceFallback()
      })

      map.on('moveend', syncViewport)

      ro = new ResizeObserver(() => {
        map?.resize()
      })
      ro.observe(wrapper)
      map.resize()
    }

    raf = requestAnimationFrame(mountMap)

    return () => {
      cancelled = true
      cancelAnimationFrame(raf)
      ro?.disconnect()
      overlayRef.current = null
      if (map) {
        map.remove()
      }
      mapInstance.current = null
      setMapReady(false)
      setBasemap('loading')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- map mounts once
  }, [])

  return (
    <div
      ref={wrapperRef}
      className={cn(
        'relative h-full min-h-[320px] w-full overflow-hidden rounded-2xl border border-[#EEF0F3] bg-[#E8ECF0] shadow-[0_1px_2px_rgba(10,11,13,0.04)]',
        className,
      )}
    >
      <div
        ref={mapRef}
        className="relative h-full w-full"
        style={{ cursor: hover ? 'pointer' : 'grab' }}
      />
      {!mapReady && (
        <div className="absolute inset-0 z-[1] flex items-center justify-center bg-[#F9FAFB] text-sm text-[#9397A0]">
          Loading map…
        </div>
      )}

      {/* Real forecast tooltip — every number is guarded. */}
      {hover?.kind === 'corridor' && (
        <ForecastTooltip
          x={hover.x}
          y={hover.y}
          point={hover.corridor}
          row={forecastById.get(hover.corridor.id)}
          drivers={driversByCorridor?.get(hover.corridor.id)}
          date={date}
          shift={shift}
        />
      )}
      {hover?.kind === 'incident' && <IncidentTooltip x={hover.x} y={hover.y} incident={hover.incident} />}
      {hover?.kind === 'event' && <EventTooltip x={hover.x} y={hover.y} event={hover.event} />}

      {/* Click an active event → full detail card (NO veh_no). */}
      {selectedEvent && (
        <EventDetailCard event={selectedEvent} onClose={() => setSelectedEvent(null)} />
      )}

      <div className="absolute right-3 top-3 z-20 flex items-center gap-2">
        {basemap !== 'loading' && (
          <span className="rounded-full border border-[#EEF0F3] bg-white/90 px-2.5 py-1 text-[10px] font-medium text-[#9397A0] backdrop-blur-sm">
            {BASEMAP_LABELS[basemap]}
          </span>
        )}
        <ModelPanel />
      </div>

      {/* Compact legend — single row, sits above the time scrubber. */}
      <div className="pointer-events-none absolute bottom-9 right-2 z-10 hidden items-center gap-1.5 rounded-lg border border-[#EEF0F3] bg-white/95 px-2 py-1 text-[9px] shadow-[0_1px_4px_rgba(10,11,13,0.05)] backdrop-blur-sm sm:flex">
        <span className="font-medium text-[#9397A0]">Risk</span>
        <div className="flex gap-px">
          {[1, 2, 3, 5, 7].map((lvl) => (
            <div key={lvl} className="h-1.5 w-2.5 rounded-sm" style={{ background: riskColor(lvl) }} />
          ))}
        </div>
        <span className="text-[#9397A0]">·</span>
        <span className="text-[#5B616E]">
          <span className="text-[#0052FF]">●</span> unit{' '}
          <span className="text-[#CF202F]">◉</span> inc
        </span>
      </div>

      <div className="pointer-events-auto absolute left-3 top-3 z-10 flex items-center gap-2 rounded-2xl border border-[#EEF0F3] bg-white/95 px-3 py-2 text-xs shadow-[0_2px_8px_rgba(10,11,13,0.06)] backdrop-blur-sm">
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={layers.hoysala}
            onChange={() => toggleLayer('hoysala')}
            className="accent-[#0052FF]"
          />
          <span className={cn('text-[11px] font-medium', layers.hoysala ? 'text-[#0052FF]' : 'text-[#5B616E]')}>
            Hoysala GPS
          </span>
        </label>
        <span className="h-3.5 w-px bg-[#EEF0F3]" />
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={layers.severity}
            onChange={() => toggleLayer('severity')}
            className="accent-[#7C3AED]"
          />
          <span className={cn('text-[11px] font-medium', layers.severity ? 'text-[#7C3AED]' : 'text-[#5B616E]')}>
            Severity
          </span>
        </label>
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={layers.clearance}
            onChange={() => toggleLayer('clearance')}
            className="accent-[#0052FF]"
          />
          <span className={cn('text-[11px] font-medium', layers.clearance ? 'text-[#0052FF]' : 'text-[#5B616E]')}>
            Clearance
          </span>
        </label>
        <label className="flex cursor-pointer items-center gap-1.5">
          <input
            type="checkbox"
            checked={layers.criticality}
            onChange={() => toggleLayer('criticality')}
            className="accent-[#F59E0B]"
          />
          <span className={cn('text-[11px] font-medium', layers.criticality ? 'text-[#B45309]' : 'text-[#5B616E]')}>
            Criticality
          </span>
        </label>
      </div>
    </div>
  )
}

/** White Coinbase card showing the ACTUAL forecast for a corridor. */
function ForecastTooltip({
  x,
  y,
  point,
  row,
  drivers,
  date,
  shift,
}: {
  x: number
  y: number
  point: RiskPoint
  row?: ForecastRow
  drivers?: string[]
  date?: string
  shift?: number
}) {
  const lp = row?.lambda_point
  const lu = row?.lambda_upper ?? point.lambda_upper
  const conf = row?.conf
  const driverList = drivers && drivers.length ? drivers : FALLBACK_DRIVERS
  const accent = riskColor(lu)
  return (
    <div
      className="pointer-events-none absolute z-30 w-[248px] -translate-x-1/2 -translate-y-[calc(100%+14px)] rounded-2xl border border-[#EEF0F3] bg-white p-3 shadow-[0_8px_28px_rgba(10,11,13,0.14)]"
      style={{ left: x, top: y }}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-[13px] font-bold text-[#0A0B0D]">{point.name}</p>
        <span
          className="shrink-0 rounded-full px-1.5 py-0.5 text-[10px] font-bold"
          style={{ background: `${accent}1a`, color: accent }}
        >
          {riskLabel(lu)}
        </span>
      </div>
      <p className="mt-1.5 text-[12px] text-[#5B616E]">
        Predicted <span className="font-semibold text-[#0A0B0D]">{lp != null ? lp.toFixed(1) : '—'}</span> incidents
        this shift
      </p>
      <p className="text-[11px] text-[#9397A0]">
        90% CI {lp != null ? lp.toFixed(1) : '—'}–{lu != null ? lu.toFixed(1) : '—'} · confidence{' '}
        {conf != null ? `${(conf * 100).toFixed(0)}%` : '—'}
      </p>
      {point.zone && <p className="mt-0.5 text-[11px] text-[#9397A0]">{point.zone}</p>}
      <p className="mt-1.5 text-[11px] leading-snug text-[#5B616E]">
        <span className="font-medium text-[#0A0B0D]">drivers:</span> {driverList.slice(0, 2).join(' · ')}
      </p>
      <p className="mt-1.5 border-t border-[#EEF0F3] pt-1.5 font-mono text-[10px] text-[#9397A0]">
        as of {date ?? '—'} · Shift {shift ?? '—'}
      </p>
    </div>
  )
}

function IncidentTooltip({
  x,
  y,
  incident,
}: {
  x: number
  y: number
  incident: Incident & { position: [number, number] }
}) {
  return (
    <div
      className="pointer-events-none absolute z-30 w-[220px] -translate-x-1/2 -translate-y-[calc(100%+14px)] rounded-2xl border border-[#EEF0F3] bg-white p-3 shadow-[0_8px_28px_rgba(10,11,13,0.14)]"
      style={{ left: x, top: y }}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-[13px] font-bold text-[#0A0B0D]">{incident.type}</p>
        <span
          className="shrink-0 text-[10px] font-bold uppercase"
          style={{ color: incident.tier === 'critical' ? '#CF202F' : '#ED702F' }}
        >
          {incident.tier}
        </span>
      </div>
      {incident.corridor_name && <p className="mt-0.5 text-[11px] text-[#5B616E]">{incident.corridor_name}</p>}
      <p className="mt-1 font-mono text-[10px] text-[#9397A0]">
        {formatTime(incident.ts)}
        {incident.risk != null && ` · risk ${incident.risk.toFixed(1)}`}
      </p>
    </div>
  )
}

const EVENT_TONE: Record<ReplayEvent['tier'], string> = {
  critical: '#CF202F',
  high: '#ED702F',
  watch: '#0052FF',
}

/** Render reason_breakdown whether it arrives as an object, JSON string, or text. */
function formatReasonBreakdown(raw: ReplayEvent['reason_breakdown']): string | null {
  if (raw == null) return null
  let obj: Record<string, number> | null = null
  if (typeof raw === 'string') {
    const trimmed = raw.trim()
    if (!trimmed) return null
    if (trimmed.startsWith('{')) {
      try {
        obj = JSON.parse(trimmed)
      } catch {
        return trimmed
      }
    } else {
      return trimmed
    }
  } else if (typeof raw === 'object') {
    obj = raw
  }
  if (!obj) return null
  const parts = Object.entries(obj)
    .filter(([, v]) => typeof v === 'number' && Number.isFinite(v))
    .sort((a, b) => b[1] - a[1])
    .slice(0, 3)
    .map(([k, v]) => `${k} ${Math.round(v * 100)}%`)
  return parts.length ? parts.join(' · ') : null
}

/** Lightweight hover card for a live ASTraM event. */
function EventTooltip({ x, y, event }: { x: number; y: number; event: ReplayEvent }) {
  const tone = EVENT_TONE[event.tier]
  return (
    <div
      className="pointer-events-none absolute z-30 w-[224px] -translate-x-1/2 -translate-y-[calc(100%+14px)] rounded-2xl border border-[#EEF0F3] bg-white p-3 shadow-[0_8px_28px_rgba(10,11,13,0.14)]"
      style={{ left: x, top: y }}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="truncate text-[13px] font-bold text-[#0A0B0D]">{event.type}</p>
        <span className="shrink-0 text-[10px] font-bold uppercase" style={{ color: tone }}>
          {event.tier}
        </span>
      </div>
      <p className="mt-0.5 truncate text-[11px] text-[#5B616E]">{event.corridor_name}</p>
      <p className="mt-1 font-mono text-[10px] text-[#9397A0]">
        {formatTime(event.ts_start)}
        {event.requires_road_closure && ' · road closure'}
      </p>
      <p className="mt-1 text-[10px] text-[#9397A0]">click for detail</p>
    </div>
  )
}

/** Full event detail card pinned bottom-right (NO veh_no — by spec). */
function EventDetailCard({ event, onClose }: { event: ReplayEvent; onClose: () => void }) {
  const tone = EVENT_TONE[event.tier]
  const reason = formatReasonBreakdown(event.reason_breakdown)
  return (
    <div className="absolute bottom-3 right-3 z-30 w-[280px] rounded-2xl border border-[#EEF0F3] bg-white p-4 text-left shadow-[0_8px_28px_rgba(10,11,13,0.14)]">
      <div className="flex items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="truncate text-[14px] font-bold text-[#0A0B0D]">{event.type}</p>
          <p className="mt-0.5 truncate text-[11px] text-[#5B616E]">{event.corridor_name}</p>
        </div>
        <div className="flex shrink-0 items-center gap-1.5">
          <span
            className="rounded-full px-1.5 py-0.5 text-[10px] font-bold uppercase"
            style={{ background: `${tone}1a`, color: tone }}
          >
            {event.tier}
          </span>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close event detail"
            className="flex h-6 w-6 items-center justify-center rounded-md text-[#9397A0] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]"
          >
            ×
          </button>
        </div>
      </div>

      {event.requires_road_closure && (
        <span className="mt-2 inline-flex items-center gap-1 rounded-full bg-[#FFF0F0] px-2 py-0.5 text-[10px] font-semibold text-[#CF202F]">
          Road closure required
        </span>
      )}

      <dl className="mt-2.5 space-y-1 text-[11px]">
        {event.cause && <DetailRow label="Cause" value={event.cause} />}
        {event.veh_type && <DetailRow label="Vehicle" value={event.veh_type} />}
        {event.junction && <DetailRow label="Junction" value={event.junction} />}
        {event.zone && <DetailRow label="Zone" value={event.zone} />}
        {event.priority && <DetailRow label="Priority" value={event.priority} />}
        {reason && <DetailRow label="Reason" value={reason} />}
      </dl>

      <p className="mt-2.5 border-t border-[#EEF0F3] pt-2 font-mono text-[10px] text-[#9397A0]">
        {formatTime(event.ts_start)}
        {event.active ? ` · active ${Math.round(event.ageMin)}m` : ' · resolved'}
      </p>
    </div>
  )
}

function DetailRow({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="shrink-0 text-[#9397A0]">{label}</dt>
      <dd className="min-w-0 truncate text-right font-medium text-[#0A0B0D]">{value}</dd>
    </div>
  )
}
