'use client'

import React, { useEffect, useRef } from 'react'
import { ScatterplotLayer } from '@deck.gl/layers'
import { DeckGL } from '@deck.gl/react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { Zone, Unit, Incident } from '@/lib/types'

interface MapContainerProps {
  zones?: Zone[]
  incidents?: Incident[]
  units?: Unit[]
  onIncidentClick?: (incident: Incident) => void
  onUnitClick?: (unit: Unit) => void
  className?: string
}

export function MapContainer({
  zones = [],
  incidents = [],
  units = [],
  onIncidentClick,
  onUnitClick,
  className = '',
}: MapContainerProps) {
  const mapContainer = useRef<HTMLDivElement>(null)
  const map = useRef<maplibregl.Map | null>(null)

  const bengaluruCenter = { lat: 13.0827, lng: 77.5946 }

  useEffect(() => {
    if (!mapContainer.current) return

    // Initialize MapLibre GL map with light style
    map.current = new maplibregl.Map({
      container: mapContainer.current,
      style: 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json',
      center: [bengaluruCenter.lng, bengaluruCenter.lat],
      zoom: 11,
      pitch: 0,
      bearing: 0,
    })

    return () => {
      map.current?.remove()
    }
  }, [])

  // deck.gl layers with Coinbase color scheme
  const incidentData = incidents.map((i) => ({
    ...i,
    position: [i.location.lng, i.location.lat],
    color:
      i.severity === 'critical'
        ? [242, 90, 100, 255] // #f25a64 - Destructive red
        : i.severity === 'high'
          ? [255, 168, 29, 255] // #ffa81d - Orange
          : i.severity === 'medium'
            ? [0, 82, 255, 255] // #0052ff - Coinbase Blue
            : [5, 193, 105, 255], // #05c169 - Green (available)
    size: i.severity === 'critical' ? 400 : i.severity === 'high' ? 300 : 200,
  }))

  const unitData = units.map((u) => ({
    ...u,
    position: [u.location.lng, u.location.lat],
    color: u.available ? [5, 193, 105, 255] : [242, 90, 100, 255], // Green available, red unavailable
    size: 150,
  }))

  const layers = [
    new ScatterplotLayer({
      id: 'incidents',
      data: incidentData,
      pickable: true,
      getPosition: (d: any) => d.position,
      getRadius: (d: any) => d.size,
      getFillColor: (d: any) => d.color,
      radiusScale: 0.01,
      radiusMinPixels: 4,
      radiusMaxPixels: 30,
      onHover: (info: any) => {
        if (mapContainer.current) {
          mapContainer.current.style.cursor = info.object ? 'pointer' : 'grab'
        }
      },
      onClick: (info: any) => {
        if (info.object && onIncidentClick) {
          onIncidentClick(info.object)
        }
      },
    }),
    new ScatterplotLayer({
      id: 'units',
      data: unitData,
      pickable: true,
      getPosition: (d: any) => d.position,
      getRadius: (d: any) => d.size,
      getFillColor: (d: any) => d.color,
      radiusScale: 0.01,
      radiusMinPixels: 3,
      radiusMaxPixels: 20,
      onHover: (info: any) => {
        if (mapContainer.current) {
          mapContainer.current.style.cursor = info.object ? 'pointer' : 'grab'
        }
      },
      onClick: (info: any) => {
        if (info.object && onUnitClick) {
          onUnitClick(info.object)
        }
      },
    }),
  ]

  return (
    <div className={`relative w-full h-full rounded-[20px] overflow-hidden border border-border bg-secondary ${className}`}>
      <div ref={mapContainer} className="w-full h-full" />
      <DeckGL
        initialViewState={{
          longitude: bengaluruCenter.lng,
          latitude: bengaluruCenter.lat,
          zoom: 11,
          pitch: 0,
          bearing: 0,
        }}
        controller={true}
        layers={layers}
        style={{ position: 'absolute', top: '0', left: '0', width: '100%', height: '100%' }}
      />

      {/* Map Legend */}
      <div className="absolute bottom-4 left-4 bg-white/95 backdrop-blur-sm border border-border rounded-[16px] p-5 text-xs space-y-3 max-w-xs shadow-sm z-10">
        <p className="font-semibold text-foreground">Legend</p>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-destructive" />
          <span className="text-muted-foreground">Critical Incidents</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-orange-500" />
          <span className="text-muted-foreground">High Priority</span>
        </div>
        <div className="flex items-center gap-2">
          <div className="w-3 h-3 rounded-full bg-accent" />
          <span className="text-muted-foreground">Available Units</span>
        </div>
      </div>
    </div>
  )
}
