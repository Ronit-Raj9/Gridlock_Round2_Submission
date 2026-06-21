/** Mappls Web Maps JS v3 — dynamic loader + minimal types. */

export const MAPPLS_SDK_VERSION = '3.0'

export function mapplsAccessToken(): string | null {
  return (
    process.env.NEXT_PUBLIC_MAPPLS_ACCESS_TOKEN ??
    process.env.NEXT_PUBLIC_MAPPLS_REST_KEY ??
    null
  )
}

export function mapplsEnabled(): boolean {
  return process.env.NEXT_PUBLIC_ENABLE_MAPPLS === 'true' && Boolean(mapplsAccessToken())
}

/** Must match a domain whitelisted in the Mappls Web app (incl. trailing slash if saved that way). */
export function mapplsDomain(): string {
  if (process.env.NEXT_PUBLIC_MAPPLS_DOMAIN) {
    return process.env.NEXT_PUBLIC_MAPPLS_DOMAIN
  }
  if (typeof window !== 'undefined') {
    const { protocol, host } = window.location
    return `${protocol}//${host}/`
  }
  return 'http://localhost:3000/'
}

export function mapplsSdkUrl(token: string, domain?: string): string {
  const params = new URLSearchParams({
    v: MAPPLS_SDK_VERSION,
    access_token: token,
    domain: domain ?? mapplsDomain(),
  })
  return `https://sdk.mappls.com/map/sdk/web?${params}`
}

export interface MapplsLatLng {
  lat: number
  lng: number
}

export interface MapplsMapOptions {
  center?: MapplsLatLng
  zoom?: number
  geolocation?: boolean
  searchable?: boolean
}

export interface MapplsMap {
  on(event: string, handler: () => void): void
  remove?(): void
  getCenter?(): MapplsLatLng
  getZoom?(): number
}

export interface MapplsMarkerOptions {
  map: MapplsMap
  position: MapplsLatLng
  popupHtml?: string
  draggable?: boolean
}

export interface MapplsMarker {
  remove?(): void
}

export interface MapplsGeoJsonOptions {
  map: MapplsMap
  data: GeoJSON.FeatureCollection
  fitbounds?: boolean
  cType?: number
  stroke?: string
  strokeWidth?: number
  strokeOpacity?: number
}

export interface MapplsSdk {
  Map: new (container: string | HTMLElement, options?: MapplsMapOptions) => MapplsMap
  Marker: new (options: MapplsMarkerOptions) => MapplsMarker
  addGeoJson: (options: MapplsGeoJsonOptions) => unknown
  remove: (options: { map: MapplsMap; layer: unknown }) => void
}

declare global {
  interface Window {
    mappls?: MapplsSdk
  }
}

let loadPromise: Promise<MapplsSdk> | null = null

export function loadMapplsSdk(): Promise<MapplsSdk> {
  if (typeof window === 'undefined') {
    return Promise.reject(new Error('Mappls SDK can only load in the browser'))
  }

  if (window.mappls) return Promise.resolve(window.mappls)
  if (loadPromise) return loadPromise

  const token = mapplsAccessToken()
  if (!token) return Promise.reject(new Error('Mappls access token is not configured'))

  loadPromise = new Promise((resolve, reject) => {
    const existing = document.querySelector<HTMLScriptElement>('script[data-mappls-sdk]')
    if (existing) {
      existing.addEventListener('load', () => {
        if (window.mappls) resolve(window.mappls)
        else reject(new Error('Mappls SDK script loaded but mappls global is missing'))
      })
      existing.addEventListener('error', () => reject(new Error('Mappls SDK script failed to load')))
      return
    }

    const script = document.createElement('script')
    script.src = mapplsSdkUrl(token)
    script.async = true
    script.dataset.mapplsSdk = 'true'
    script.onload = () => {
      if (window.mappls) resolve(window.mappls)
      else reject(new Error('Mappls SDK script loaded but mappls global is missing'))
    }
    script.onerror = () =>
      reject(
        new Error(
          `Mappls SDK blocked for domain "${mapplsDomain()}" — check Web Maps JS allocation, whitelist match, and open the app on that exact URL`,
        ),
      )
    document.head.appendChild(script)
  })

  return loadPromise
}