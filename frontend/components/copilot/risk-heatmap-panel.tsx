'use client'

import { useQuery } from '@tanstack/react-query'
import { BarChart3 } from 'lucide-react'
import { api } from '@/lib/api/client'
import { corridorName } from '@/lib/corridor-helpers'
import { useShiftContext } from '@/hooks/use-shift-context'
import { RiskBadge } from '@/components/coinbase/primitives'
import { Panel } from '@/components/layout/page-scaffold'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, Cell } from 'recharts'
import { cn } from '@/lib/utils'

function riskColor(lambda: number): string {
  if (lambda >= 4) return '#CF202F'
  if (lambda >= 2.5) return '#ED702F'
  if (lambda >= 1.5) return '#F5A623'
  return '#0052FF'
}

export function RiskHeatmapToggle({
  open,
  onToggle,
}: {
  open: boolean
  onToggle: () => void
}) {
  return (
    <button
      type="button"
      onClick={onToggle}
      className={cn(
        'inline-flex h-8 items-center gap-1.5 rounded-lg border px-2.5 text-xs font-semibold transition-colors',
        open
          ? 'border-[#0052FF]/25 bg-[#EBF1FF] text-[#0052FF]'
          : 'border-[#EEF0F3] bg-white text-[#5B616E] hover:border-[#DCDFE4] hover:text-[#0A0B0D]',
      )}
      aria-pressed={open}
      aria-label={open ? 'Hide risk heatmap' : 'Show risk heatmap'}
    >
      <BarChart3 className="h-3.5 w-3.5" />
      Risk heatmap
    </button>
  )
}

export function RiskHeatmapPanel({ className }: { className?: string }) {
  const { date, shift } = useShiftContext()
  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: forecast = [] } = useQuery({
    queryKey: ['forecast', date, shift],
    queryFn: () => api.forecast(date, shift),
  })

  const top = forecast.slice(0, 8)
  const chartData = top.map((f) => ({
    name: corridorName(corridors, f.corridor_id).slice(0, 14),
    lambda: f.lambda_upper,
    id: f.corridor_id,
  }))

  return (
    <Panel
      title="Risk heatmap"
      meta={<span className="text-[10px] text-[#9397A0]">λ upper · S{shift}</span>}
      className={cn('h-full min-h-0', className)}
      bodyClassName="flex min-h-0 flex-col gap-3 p-3"
    >
      <div className="h-44 min-h-[176px] w-full min-w-0 shrink-0">
        <ResponsiveContainer width="100%" height="100%" minWidth={0} minHeight={176}>
          <BarChart
            data={chartData}
            layout="vertical"
            margin={{ left: 0, right: 12, top: 4, bottom: 4 }}
          >
            <XAxis
              type="number"
              tick={{ fontSize: 9, fill: '#9397A0' }}
              axisLine={false}
              tickLine={false}
              domain={[0, 'auto']}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={88}
              tick={{ fontSize: 9, fill: '#5B616E' }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip
              formatter={(v) => (typeof v === 'number' ? v.toFixed(2) : String(v ?? ''))}
              contentStyle={{
                fontSize: 11,
                borderRadius: 8,
                border: '1px solid #EEF0F3',
                boxShadow: '0 2px 8px rgba(10,11,13,0.06)',
              }}
            />
            <Bar dataKey="lambda" radius={[0, 4, 4, 0]} barSize={12}>
              {chartData.map((entry) => (
                <Cell key={entry.id} fill={riskColor(entry.lambda)} />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto rounded-xl border border-[#EEF0F3] bg-[#FAFBFC]">
        {top.map((f, i) => (
          <div
            key={f.corridor_id}
            className={cn(
              'flex items-center justify-between gap-2 px-3 py-2',
              i > 0 && 'border-t border-[#EEF0F3]',
            )}
          >
            <span className="truncate text-[11px] font-medium text-[#5B616E]">
              {corridorName(corridors, f.corridor_id)}
            </span>
            <div className="flex shrink-0 items-center gap-1.5">
              <RiskBadge lambda={f.lambda_upper} />
              <span className="font-mono text-[11px] font-semibold tabular-nums text-[#0A0B0D]">
                {f.lambda_upper.toFixed(2)}
              </span>
            </div>
          </div>
        ))}
      </div>
    </Panel>
  )
}