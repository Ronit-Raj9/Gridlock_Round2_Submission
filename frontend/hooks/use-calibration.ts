'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'

/** GET /model-card/calibration — recalibration bin table + before/after MAE & slope. */
export function useCalibration() {
  return useQuery({
    queryKey: ['calibration'],
    queryFn: () => api.calibration(),
    staleTime: 30_000,
  })
}
