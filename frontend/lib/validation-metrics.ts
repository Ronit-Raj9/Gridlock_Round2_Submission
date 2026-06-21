import type { ModelCard, ValidationPack } from '@/types/api'

export interface DerivedMetrics {
  poisson_dev: number | null
  picp: number | null
  pai: number | null
  precision_at_k: number | null
  n_corridors: number | null
  optimized_coverage: number | null
  no_action_coverage: number | null
  optimized_resp: number | null
  no_action_resp: number | null
}

export function metricsFromValidation(validation?: ValidationPack | null, modelCard?: ModelCard | null): DerivedMetrics {
  const metrics = (validation?.metrics ?? modelCard?.metrics ?? {}) as Record<string, unknown>
  const walkForward = (metrics.walk_forward ?? {}) as Record<string, number>

  const forecastRows = validation?.forecast_vs_baselines ?? []
  const modelRow = forecastRows.find((r) => r.method === 'model' || r.method === 'Praharī')

  const pareto = validation?.allocation_pareto ?? []
  const optimized = pareto.find((r) => r.method === 'optimized' || r.method === 'mclp')
  const noAction = pareto.find((r) => r.method === 'no_action')

  return {
    poisson_dev: modelRow?.poisson_dev ?? walkForward.poisson_dev ?? (metrics.poisson_dev as number) ?? null,
    picp: (metrics.picp_0_90 as number) ?? (metrics.picp as number) ?? null,
    pai: walkForward.pai ?? (metrics.pai as number) ?? null,
    precision_at_k:
      modelRow?.precision_at_5 ?? walkForward.precision_at_k ?? (metrics.precision_at_k as number) ?? null,
    n_corridors: (metrics.n_corridors as number) ?? null,
    optimized_coverage: optimized?.coverage_pct ?? null,
    no_action_coverage: noAction?.coverage_pct ?? null,
    optimized_resp: optimized?.exp_resp_min ?? null,
    no_action_resp: noAction?.exp_resp_min ?? null,
  }
}