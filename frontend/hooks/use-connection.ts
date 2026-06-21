'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'
import { useUiStore } from '@/stores/ui-store'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useEffect } from 'react'

export type DataSource = 'live' | 'fixtures' | 'offline'

export function useConnection() {
  const setConnectionLive = useUiStore((s) => s.setConnectionLive)
  const { date, shift } = useShiftContext()

  const { data, isError, isSuccess } = useQuery({
    queryKey: ['connection', date, shift],
    queryFn: async () => {
      const [health, ready, incidents] = await Promise.all([
        api.health(),
        api.ready(),
        api.incidents(date, shift).catch(() => ({ incidents: [], source: 'offline' as const })),
      ])
      const backendUp = health.status === 'ok' && ready.ready
      const source: DataSource = !backendUp
        ? 'offline'
        : incidents.source === 'fixtures'
          ? 'fixtures'
          : 'live' // dataset-replay, live feeds, etc.
      return { health, ready, live: backendUp, source }
    },
    refetchInterval: 15_000,
    retry: 1,
  })

  useEffect(() => {
    if (isSuccess && data) setConnectionLive(data.live && data.source === 'live')
    if (isError) setConnectionLive(false)
  }, [data, isError, isSuccess, setConnectionLive])

  return {
    live: data?.live ?? false,
    ready: data?.ready.ready ?? false,
    source: (data?.source ?? 'offline') as DataSource,
  }
}