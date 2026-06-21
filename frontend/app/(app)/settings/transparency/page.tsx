'use client'

import { useQuery } from '@tanstack/react-query'
import { Shield, ShieldCheck } from 'lucide-react'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'

export default function TransparencyPage() {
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