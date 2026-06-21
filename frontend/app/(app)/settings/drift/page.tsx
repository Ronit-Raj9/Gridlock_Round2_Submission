'use client'

import { useQuery } from '@tanstack/react-query'
import { Activity, AlertTriangle, CheckCircle } from 'lucide-react'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'
import { cn } from '@/lib/utils'

function FeatureStatus({ status }: { status: string }) {
  const ok = status === 'ok'
  return (
    <span
      className="rounded-full px-2 py-0.5 text-[10px] font-medium"
      style={{
        background: ok ? '#09855118' : '#ED702F18',
        color: ok ? '#098551' : '#ED702F',
      }}
    >
      {status}
    </span>
  )
}

function MetricCard({
  label,
  value,
  unit,
  delta,
  invertDelta,
}: {
  label: string
  value: string | number
  unit?: string
  delta?: number
  invertDelta?: boolean
}) {
  const deltaColor =
    delta === undefined
      ? undefined
      : (invertDelta ? delta < 0 : delta > 0)
        ? 'text-[#098551]'
        : delta === 0
          ? 'text-[#9397A0]'
          : 'text-[#CF202F]'

  return (
    <div className="flex min-w-0 flex-1 flex-col justify-center rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className="mt-0.5 text-base font-bold tabular-nums leading-none text-[#0A0B0D] lg:text-lg">
        {value}
        {unit && <span className="ml-0.5 text-[11px] font-medium text-[#5B616E]">{unit}</span>}
      </p>
      {delta !== undefined && (
        <p className={cn('mt-0.5 text-[10px] font-medium tabular-nums', deltaColor)}>
          {delta > 0 ? '+' : ''}
          {delta.toFixed(0)}
          {unit ?? ''} vs threshold
        </p>
      )}
    </div>
  )
}

export default function DriftPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['drift'],
    queryFn: api.drift,
  })

  const healthy = data?.status === 'healthy'

  return (
    <div className="flex flex-col gap-2">
      {isLoading ? (
        <Panel title="Drift monitor" bodyClassName="p-3">
          <p className="text-[11px] text-[#9397A0]">Loading drift metrics…</p>
        </Panel>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <MetricCard
              label="Data drift"
              value={(data!.data_drift_score * 100).toFixed(0)}
              unit="%"
              delta={data!.data_drift_score * 100 - data!.threshold * 100}
              invertDelta
            />
            <MetricCard
              label="Prediction drift"
              value={(data!.prediction_drift_score * 100).toFixed(0)}
              unit="%"
            />
            <MetricCard label="Last retrain" value={data!.last_retrain} />
          </div>

          <Panel
            title="Feature drift (PSI)"
            meta={
              healthy ? (
                <span className="inline-flex items-center gap-1 text-[10px] font-medium text-[#098551]">
                  <CheckCircle className="h-3.5 w-3.5" /> Healthy
                </span>
              ) : (
                <span className="inline-flex items-center gap-1 text-[10px] font-medium text-[#ED702F]">
                  <AlertTriangle className="h-3.5 w-3.5" /> Watch
                </span>
              )
            }
            bodyClassName="p-3"
          >
            <div className="mb-2 flex items-center gap-1.5">
              <Activity className="h-4 w-4 text-[#0052FF]" />
              <p className="text-[10px] text-[#9397A0]">F38 — Evidently-style data & prediction drift (stub)</p>
            </div>
            <div className="space-y-2">
              {data!.features.map((f) => (
                <div
                  key={f.name}
                  className="flex items-center justify-between border-b border-[#F9FAFB] py-1.5 last:border-0"
                >
                  <span className="text-[11px] font-medium text-[#0A0B0D]">{f.name}</span>
                  <div className="flex items-center gap-2">
                    <span className="text-[11px] tabular-nums text-[#5B616E]">{f.psi.toFixed(2)}</span>
                    <FeatureStatus status={f.status} />
                  </div>
                </div>
              ))}
            </div>
          </Panel>

          <Panel title="Notes" bodyClassName="space-y-1.5 p-3">
            {data!.notes &&
              Object.entries(data!.notes).map(([k, v]) => (
                <p key={k} className="text-[11px] text-[#5B616E]">
                  <span className="font-medium capitalize">{k.replace(/_/g, ' ')}:</span> {v}
                </p>
              ))}
            <p className="pt-1 text-[10px] text-[#9397A0]">
              Threshold {data!.threshold} · Last check {data!.last_check}
            </p>
          </Panel>
        </>
      )}
    </div>
  )
}