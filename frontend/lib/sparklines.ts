import type { FramesResponse } from '@/types/api'
import type { ShiftId } from '@/types/domain'

/** KPI trends across fleet sizes (p_values) from precomputed frames — real ML artifacts. */
export function kpiSparklinesFromFrames(
  frames: FramesResponse | undefined,
  shift: ShiftId,
): { coverage: number[]; response: number[]; units: number[] } {
  const bucket = frames?.shifts?.[String(shift - 1)]
  const pValues = frames?.meta?.p_values ?? []
  const coverage: number[] = []
  const response: number[] = []
  const units: number[] = []
  for (const pv of pValues) {
    const frame = bucket?.p?.[String(pv)]
    if (!frame) continue
    coverage.push(frame.coverage_pct)
    response.push(frame.exp_resp_min)
    units.push(pv)
  }
  return { coverage, response, units }
}

/** Corridor risk history sparkline (last N dates) from corridor detail API. */
export function sparklineFromHistory(history: number[] | undefined, fallback = 0): number[] {
  if (history && history.length > 0) return history
  if (fallback > 0) return Array.from({ length: 6 }, () => fallback)
  return []
}

/** Forecast band chart from backend corridor detail curve. */
export function bandDataFromCurve(
  curve: { hour: string; lambda_point: number; lambda_upper: number }[] | undefined,
) {
  if (!curve?.length) return []
  return curve.map((c) => ({
    hour: c.hour,
    point: c.lambda_point,
    upper: c.lambda_upper,
    lower: Number((c.lambda_point * 0.65).toFixed(4)),
  }))
}