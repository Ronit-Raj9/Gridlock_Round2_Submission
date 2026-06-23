import type { ShiftId } from '@/types/domain'

export const DEFAULT_DATE = '2024-03-08'
export const DEFAULT_SHIFT: ShiftId = 2
export const DEFAULT_P = 8
export const DEFAULT_TAU = 6

export const SHIFTS: Record<ShiftId, { label: string; hours: string }> = {
  1: { label: 'S1', hours: '06:00–14:00' },
  2: { label: 'S2', hours: '14:00–22:00' },
  3: { label: 'S3', hours: '22:00–06:00' },
}

export const DEMO_DATES = [
  '2024-03-04',
  '2024-03-05',
  '2024-03-06',
  '2024-03-07',
  '2024-03-08',
  '2024-03-09',
]

export const BENGALURU_CENTER = { lat: 12.9716, lon: 77.5946 }

export const MODEL_METRICS = {
  poisson_dev: 1.087,
  picp: 0.917,
  pai: 1.973,
  precision_at_k: 0.624,
  baselines: {
    seasonal_naive: 1.758,
    hist_mean: 1.136,
    uniform: 1.621,
  },
}

// Shipped headline: OR switched MEXCLP -> MCLP (allocation_summary.json / metrics.or_robustness)
export const BAU_BASELINE = { coverage_pct: 48.07, exp_resp_min: 10.81 }   // no-action baseline
export const PRAHARI_BASELINE = { coverage_pct: 92.09, exp_resp_min: 6.63 } // MCLP headline