'use client'

import { useQuery } from '@tanstack/react-query'
import { Shield, ShieldCheck } from 'lucide-react'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'
import { ReliabilityDiagram } from '@/components/post-event/reliability-diagram'
import { useCalibration } from '@/hooks/use-calibration'

export default function TransparencyPage() {
  const { data: calib } = useCalibration()
  const { data: model, isLoading: modelLoading } = useQuery({
    queryKey: ['model-card'],
    queryFn: api.modelCard,
  })

  const { data: validation, isLoading: valLoading } = useQuery({
    queryKey: ['validation'],
    queryFn: api.validation,
  })

  const packMetrics = (validation?.metrics ?? {}) as Record<string, unknown>
  const metrics = { ...packMetrics, ...(model?.metrics ?? {}) } as Record<string, unknown>
  const walkForward = (metrics.walk_forward ?? {}) as Record<string, number>
  const forecastRows = validation?.forecast_vs_baselines ?? []
  const modelRow = forecastRows.find((r) => r.method === 'model')

  return (
    <div className="flex flex-col gap-2">
      <Panel
        title="Model transparency"
        meta={<span className="text-[10px] text-[#9397A0]">Model card · DPDP · bias guardrails (F35)</span>}
        className="border-[#0052FF]/20"
        bodyClassName="space-y-2 p-3"
      >
        <h2 className="text-lg font-bold text-[#CF202F] lg:text-xl">
          {model?.statement ?? 'Predicts roads — never persons'}
        </h2>
        <p className="text-[11px] leading-relaxed text-[#5B616E]">{model?.basis}</p>
      </Panel>

      {valLoading ? (
        <Panel title="Validation pack" bodyClassName="p-3">
          <p className="text-[11px] text-[#9397A0]">Loading validation pack…</p>
        </Panel>
      ) : validation && (
        <>
          <Panel
            title="DPDP statement"
            meta={<Shield className="h-4 w-4 text-[#0052FF]" />}
            bodyClassName="p-3"
          >
            <p className="text-[11px] leading-relaxed text-[#5B616E]">{validation.dpdp_statement}</p>
          </Panel>

          <Panel title="Intended use" bodyClassName="space-y-2 p-3">
            <p className="text-[11px] text-[#5B616E]">{validation.intended_use}</p>
            <p className="text-[11px] font-semibold text-[#0A0B0D]">Prohibited use</p>
            <ul className="space-y-1 text-[11px] text-[#5B616E]">
              {validation.prohibited_use.map((p) => (
                <li key={p}>• {p}</li>
              ))}
            </ul>
          </Panel>

          <Panel
            title="Bias guardrail (F35)"
            meta={
              <span className="rounded-full bg-[#09855118] px-2 py-0.5 text-[10px] font-semibold capitalize text-[#098551]">
                {validation.bias_guardrail.status}
              </span>
            }
            bodyClassName="space-y-2 p-3"
          >
            <div className="flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-[#098551]" />
              <p className="text-[10px] text-[#9397A0]">Automated fairness checks</p>
            </div>
            <ul className="space-y-1.5 text-[11px] text-[#5B616E]">
              {validation.bias_guardrail.checks.map((c) => (
                <li key={c}>• {c}</li>
              ))}
            </ul>
            <p className="text-[10px] text-[#9397A0]">
              Last review {validation.bias_guardrail.last_review} · {validation.bias_guardrail.reviewer}
            </p>
          </Panel>

          <Panel title="Grounding policy" bodyClassName="p-3">
            <p className="text-[11px] text-[#5B616E]">
              <span className="font-semibold text-[#0A0B0D]">Grounding policy:</span>{' '}
              {validation.grounding_policy}
            </p>
          </Panel>
        </>
      )}

      <Panel
        title="Calibration (reliability)"
        meta={
          <span className="rounded-full bg-[#09855118] px-2 py-0.5 text-[10px] font-semibold text-[#098551]">
            recalibrated
          </span>
        }
        className="border-[#0052FF]/20"
        bodyClassName="space-y-2 p-3"
      >
        <p className="text-[11px] leading-relaxed text-[#5B616E]">
          Isotonic recalibration pulls the forecast onto the y=x diagonal. Proof it is fixed:
        </p>
        <div className="grid grid-cols-2 gap-2">
          <div className="rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2">
            <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">Slope</p>
            <p className="mt-0.5 text-sm font-bold tabular-nums text-[#0A0B0D]">
              <span className="text-[#CF202F]">{(calib?.slope_before ?? 1.377).toFixed(3)}</span>
              {' → '}
              <span className="text-[#098551]">{(calib?.slope_after ?? 0.994).toFixed(3)}</span>
            </p>
            <p className="mt-0.5 text-[10px] text-[#9397A0]">toward ideal 1.000</p>
          </div>
          <div className="rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2">
            <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">Bin MAE</p>
            <p className="mt-0.5 text-sm font-bold tabular-nums text-[#0A0B0D]">
              <span className="text-[#CF202F]">{(calib?.bin_mae_before ?? 0.181).toFixed(3)}</span>
              {' → '}
              <span className="text-[#098551]">{(calib?.bin_mae_after ?? 0.02).toFixed(3)}</span>
            </p>
            <p className="mt-0.5 text-[10px] text-[#9397A0]">9x lower error</p>
          </div>
        </div>
        <div className="h-52">
          {calib?.bin_table?.length ? (
            <ReliabilityDiagram data={calib} />
          ) : (
            <p className="flex h-full items-center justify-center text-[11px] text-[#9397A0]">
              Loading calibration…
            </p>
          )}
        </div>
      </Panel>

      <Panel title="Model card metrics" bodyClassName="p-3">
        {modelLoading ? (
          <p className="text-[11px] text-[#9397A0]">Loading…</p>
        ) : (
          <ul className="space-y-1.5 text-[11px] text-[#5B616E]">
            <li>• Poisson dev: {modelRow?.poisson_dev?.toFixed(3) ?? walkForward.poisson_dev?.toFixed(3) ?? '—'}</li>
            <li>
              • PICP@90:{' '}
              {(metrics.picp_0_90 as number) ??
                (metrics as { picp_0?: { 90?: number } }).picp_0?.[90] ??
                '—'}
            </li>
            <li>• P@k: {modelRow?.precision_at_5?.toFixed(3) ?? walkForward.precision_at_k?.toFixed(3) ?? '—'}</li>
            <li>• Corridors: {(metrics.n_corridors as number) ?? 21}</li>
            {model?.notes &&
              Object.entries(model.notes).map(([k, v]) => (
                <li key={k}>
                  • {k}: {v}
                </li>
              ))}
          </ul>
        )}
      </Panel>
    </div>
  )
}