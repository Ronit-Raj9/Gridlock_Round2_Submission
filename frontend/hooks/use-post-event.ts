'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'

/** GET /post-event — post-event analysis report (forecast / severity / clearance / lessons). */
export function usePostEvent() {
  return useQuery({
    queryKey: ['post-event'],
    queryFn: () => api.postEvent(),
    staleTime: 30_000,
  })
}
