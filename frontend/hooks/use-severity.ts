'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'

/** GET /severity — per-corridor incident severity index. */
export function useSeverity() {
  return useQuery({
    queryKey: ['severity'],
    queryFn: () => api.severity(),
    staleTime: 30_000,
  })
}

/** GET /severity/events — classified event rows (optionally filtered by corridor). */
export function useSeverityEvents(corridorId?: number, limit?: number) {
  return useQuery({
    queryKey: ['severity-events', corridorId ?? null, limit ?? null],
    queryFn: () => api.severityEvents(corridorId, limit),
    staleTime: 30_000,
  })
}
