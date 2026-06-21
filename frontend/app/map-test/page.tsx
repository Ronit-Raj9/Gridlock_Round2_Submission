'use client'

import { useEffect, useRef, useState } from 'react'
import { loadMapplsSdk, mapplsAccessToken, mapplsDomain, mapplsSdkUrl } from '@/lib/mappls-sdk'

export default function MapTestPage() {
  const ref = useRef<HTMLDivElement>(null)
  const [status, setStatus] = useState('idle')
  const [detail, setDetail] = useState('')

  useEffect(() => {
    const token = mapplsAccessToken()
    if (!token) {
      setStatus('error')
      setDetail('No NEXT_PUBLIC_MAPPLS_ACCESS_TOKEN in env')
      return
    }

    setStatus('loading')
    setDetail(`domain=${mapplsDomain()} · SDK: ${mapplsSdkUrl(token).replace(token, '***').replace(/domain=[^&]+/, 'domain=***')}`)

    loadMapplsSdk()
      .then((sdk) => {
        if (!ref.current) return
        const map = new sdk.Map(ref.current, {
          center: { lat: 12.9716, lng: 77.5946 },
          zoom: 11,
        })
        map.on('load', () => {
          setStatus('ok')
          setDetail('Mappls map loaded — Bengaluru basemap should be visible')
        })
        setTimeout(() => {
          setStatus((s) => (s === 'loading' ? 'timeout' : s))
        }, 8000)
      })
      .catch((err) => {
        setStatus('error')
        setDetail(err instanceof Error ? err.message : String(err))
      })
  }, [])

  return (
    <div className="h-screen flex flex-col p-4 gap-3 bg-[#F9FAFB]">
      <div className="text-sm">
        <strong>Mappls test</strong> — status: <code>{status}</code>
        <p className="text-[#5B616E] mt-1">{detail}</p>
      </div>
      <div ref={ref} className="flex-1 rounded-xl border border-[#EEF0F3] bg-white" />
    </div>
  )
}