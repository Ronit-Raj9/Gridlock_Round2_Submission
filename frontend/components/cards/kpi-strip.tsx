'use client'

import { DeltaText, Sparkline } from '@/components/coinbase/primitives'
import { cn } from '@/lib/utils'

interface KpiStripProps {
  coverage: number
  coverageDelta: number
  response: number
  responseDelta: number
  units: number
  openIncidents: number
  coverageSpark: number[]
  responseSpark: number[]
  unitsSpark: number[]
  compact?: boolean
  className?: string
}

function Metric({
  label,
  value,
  unit,
  delta,
  invertDelta,
  spark,
  accent,
  compact,
}: {
  label: string
  value: string | number
  unit?: string
  delta?: number
  invertDelta?: boolean
  spark?: number[]
  accent?: string
  compact?: boolean
}) {
  if (compact) {
    return (
      <div
        className={cn(
          'flex min-w-0 flex-1 items-center gap-2 rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-1.5',
          accent,
        )}
      >
        <div className="min-w-0 flex-1">
          <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
          <div className="flex items-baseline gap-1.5">
            <p className="text-base font-bold tabular-nums leading-none text-[#0A0B0D]">
              {value}
              {unit && <span className="ml-0.5 text-[11px] font-medium text-[#5B616E]">{unit}</span>}
            </p>
            {delta !== undefined && <DeltaText value={delta} invert={invertDelta} />}
          </div>
        </div>
        {spark && spark.length > 0 && (
          <div className="hidden h-6 w-12 shrink-0 sm:block">
            <Sparkline data={spark} className="h-full w-full" />
          </div>
        )}
      </div>
    )
  }

  return (
    <div
      className={cn(
        'flex min-w-0 flex-col justify-between rounded-2xl border border-[#EEF0F3] bg-white px-4 py-3.5 shadow-[0_1px_2px_rgba(10,11,13,0.04)]',
        accent,
      )}
    >
      <p className="text-[11px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <div className="mt-2 flex items-end justify-between gap-2">
        <div>
          <p className="text-2xl font-bold tabular-nums tracking-tight text-[#0A0B0D]">
            {value}
            {unit && <span className="ml-0.5 text-sm font-medium text-[#5B616E]">{unit}</span>}
          </p>
          {delta !== undefined && (
            <div className="mt-0.5">
              <DeltaText value={delta} invert={invertDelta} />
            </div>
          )}
        </div>
        {spark && spark.length > 0 && <Sparkline data={spark} />}
      </div>
    </div>
  )
}

export function KpiStrip({
  coverage,
  coverageDelta,
  response,
  responseDelta,
  units,
  openIncidents,
  coverageSpark,
  responseSpark,
  unitsSpark,
  compact,
  className,
}: KpiStripProps) {
  if (compact) {
    return (
      <div className={cn('flex min-w-0 flex-1 gap-1.5', className)}>
        <Metric
          label="Coverage"
          value={coverage.toFixed(1)}
          unit="%"
          delta={coverageDelta}
          spark={coverageSpark}
          compact
        />
        <Metric
          label="Response"
          value={response.toFixed(1)}
          unit="m"
          delta={responseDelta}
          invertDelta
          spark={responseSpark}
          compact
        />
        <Metric label="Units" value={units} spark={unitsSpark} compact />
        <Metric
          label="Incidents"
          value={openIncidents}
          accent={openIncidents > 5 ? 'bg-[#FFF0F0]/60 ring-1 ring-[#CF202F]/10' : undefined}
          compact
        />
      </div>
    )
  }

  return (
    <div className={cn('grid grid-cols-2 gap-2.5 lg:grid-cols-4 lg:gap-3', className)}>
      <Metric
        label="Coverage"
        value={coverage.toFixed(1)}
        unit="%"
        delta={coverageDelta}
        spark={coverageSpark}
      />
      <Metric
        label="Response"
        value={response.toFixed(1)}
        unit="m"
        delta={responseDelta}
        invertDelta
        spark={responseSpark}
      />
      <Metric label="Units" value={units} spark={unitsSpark} />
      <Metric
        label="Open incidents"
        value={openIncidents}
        accent={openIncidents > 5 ? 'bg-[#FFF0F0]/60 ring-1 ring-[#CF202F]/10' : undefined}
      />
    </div>
  )
}