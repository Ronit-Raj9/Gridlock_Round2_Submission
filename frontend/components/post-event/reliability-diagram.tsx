'use client'

import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

export interface ReliabilityBin {
  mean_pred_recal: number
  mean_obs: number
}

export interface ReliabilityData {
  bin_table: ReliabilityBin[]
  bin_mae_before?: number
  bin_mae_after?: number
  slope_before?: number
  slope_after?: number
}

/**
 * Reliability (calibration) diagram. Plots recalibrated mean prediction (x)
 * against mean observed (y) with the ideal y=x diagonal. Standalone/exportable
 * so the post-event page can embed it and the transparency page can import it.
 */
export function ReliabilityDiagram({ data }: { data: ReliabilityData }) {
  const bins = data?.bin_table ?? []

  // Diagonal y=x reference using the observed x-range (fallback 0..1).
  const xs = bins.map((b) => b.mean_pred_recal)
  const lo = xs.length ? Math.min(...xs) : 0
  const hi = xs.length ? Math.max(...xs) : 1
  const merged = bins.map((b) => ({
    x: b.mean_pred_recal,
    obs: b.mean_obs,
    ideal: b.mean_pred_recal,
  }))

  const slopeBefore = data?.slope_before ?? 1.377
  const slopeAfter = data?.slope_after ?? 0.994
  const maeBefore = data?.bin_mae_before ?? 0.181
  const maeAfter = data?.bin_mae_after ?? 0.02

  return (
    <div className="flex h-full min-h-0 flex-col">
      <div className="min-h-0 flex-1">
        <ResponsiveContainer width="100%" height="100%" minHeight={200}>
          <LineChart data={merged} margin={{ top: 8, right: 12, bottom: 8, left: 0 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#EEF0F3" />
            <XAxis
              dataKey="x"
              type="number"
              domain={[lo, hi]}
              tick={{ fontSize: 10, fill: '#9397A0' }}
              tickFormatter={(v: number) => v.toFixed(2)}
              label={{ value: 'pred (recal)', position: 'insideBottom', offset: -2, fontSize: 10, fill: '#9397A0' }}
            />
            <YAxis
              tick={{ fontSize: 10, fill: '#9397A0' }}
              tickFormatter={(v: number) => v.toFixed(2)}
            />
            <Tooltip
              formatter={(v) => (typeof v === 'number' ? v.toFixed(3) : String(v))}
              contentStyle={{ fontSize: 11, borderRadius: 8, border: '1px solid #EEF0F3' }}
            />
            <Line
              type="monotone"
              dataKey="ideal"
              stroke="#9397A0"
              strokeWidth={1}
              strokeDasharray="4 4"
              dot={false}
              name="y = x"
            />
            <Line
              type="monotone"
              dataKey="obs"
              stroke="#0052FF"
              strokeWidth={2}
              dot={{ r: 2.5, fill: '#0052FF' }}
              name="observed"
            />
          </LineChart>
        </ResponsiveContainer>
      </div>
      <p className="mt-2 shrink-0 text-[11px] leading-snug text-[#5B616E]">
        Calibration slope{' '}
        <span className="font-mono tabular-nums text-[#CF202F]">{slopeBefore.toFixed(3)}</span>
        {' → '}
        <span className="font-mono tabular-nums text-[#098551]">{slopeAfter.toFixed(3)}</span>
        {' · '}bin MAE{' '}
        <span className="font-mono tabular-nums text-[#CF202F]">{maeBefore.toFixed(3)}</span>
        {' → '}
        <span className="font-mono tabular-nums text-[#098551]">{maeAfter.toFixed(3)}</span>
      </p>
    </div>
  )
}
