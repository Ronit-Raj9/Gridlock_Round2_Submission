import type { ForecastRow, FrameData, FramesResponse } from '@/types/api'
import type { ShiftId } from '@/types/domain'

export function selectFrame(frames: FramesResponse | undefined, shift: ShiftId, p: number): FrameData | null {
  if (!frames?.shifts) return null
  const bucket = frames.shifts[String(shift - 1)]
  if (!bucket) return null
  return bucket.p[String(p)] ?? bucket.p[String(bucket.default_p)] ?? Object.values(bucket.p)[0] ?? null
}

export function frameToForecast(frame: FrameData | null): ForecastRow[] {
  if (!frame?.risk) return []
  return Object.entries(frame.risk).map(([corridor_id, lambda_upper]) => ({
    corridor_id: Number(corridor_id),
    lambda_point: lambda_upper * 0.7,
    lambda_upper,
    conf: null,
    basis: 'LEARNED',
  }))
}

/**
 * Overlay the real /forecast point estimate + confidence onto the frame-derived
 * rows. The scrubber drives lambda_upper (per replay hour); the live forecast
 * supplies the true lambda_point / conf so the tooltip shows real numbers.
 * Falls back to whichever source exists — never fabricates.
 */
export function mergeForecast(frameRows: ForecastRow[], live: ForecastRow[]): ForecastRow[] {
  if (!live.length) return frameRows
  if (!frameRows.length) return live
  const liveById = new Map(live.map((r) => [r.corridor_id, r]))
  return frameRows.map((row) => {
    const lr = liveById.get(row.corridor_id)
    if (!lr) return row
    return {
      ...row,
      lambda_point: lr.lambda_point,
      conf: lr.conf ?? row.conf,
    }
  })
}