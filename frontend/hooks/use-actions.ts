'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useDeploymentStore } from '@/stores/deployment-store'

export function useActions() {
  const { date, shift } = useShiftContext()
  const p = useDeploymentStore((s) => s.p)
  const tau = useDeploymentStore((s) => s.tau)
  const robust = useDeploymentStore((s) => s.robust)

  return useQuery({
    queryKey: ['actions', date, shift, p, tau, robust],
    queryFn: () => api.actions(date, shift, p, tau, robust),
    staleTime: 30_000,
  })
}