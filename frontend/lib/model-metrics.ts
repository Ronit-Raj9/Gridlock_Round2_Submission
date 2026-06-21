import type { ModelCard } from '@/types/api'

/**
 * Parses REAL metrics out of GET /model-card (metrics.json).
 * Every field is optional and returns null when absent — never fabricated.
 * Live shape (verified):
 *   metrics.walk_forward.{poisson_dev,pai,precision_at_k,n_folds,n_test_rows}
 *   metrics.baselines.{seasonal_naive,hist_mean,uniform}.poisson_dev
 *   metrics["picp_0.90"], metrics.n_corridors, metrics.n_dates
 */

export interface BaselineDev {
  name: string
  label: string
  poisson_dev: number | null
}

export interface ModelMetrics {
  approach: string | null
  poisson_dev: number | null
  picp: number | null
  pai: number | null
  precision_at_k: number | null
  beats_all_baselines: boolean | null
  n_corridors: number | null
  n_dates: number | null
  n_folds: number | null
  baselines: BaselineDev[]
  statement: string | null
}

function num(v: unknown): number | null {
  return typeof v === 'number' && Number.isFinite(v) ? v : null
}

const BASELINE_LABELS: Record<string, string> = {
  seasonal_naive: 'naive',
  hist_mean: 'hist',
  uniform: 'uniform',
}

export function parseModelMetrics(card?: ModelCard | null): ModelMetrics {
  const metrics = (card?.metrics ?? {}) as Record<string, unknown>
  const wf = (metrics.walk_forward ?? {}) as Record<string, unknown>
  const baselineRaw = (metrics.baselines ?? {}) as Record<string, Record<string, unknown>>

  const baselines: BaselineDev[] = Object.entries(baselineRaw).map(([name, vals]) => ({
    name,
    label: BASELINE_LABELS[name] ?? name,
    poisson_dev: num(vals?.poisson_dev),
  }))

  const beats =
    typeof metrics.beats_all_baselines_poisson_dev === 'boolean'
      ? (metrics.beats_all_baselines_poisson_dev as boolean)
      : null

  return {
    // basis describes the predict-then-optimize split (LEARNED vs PRESCRIBED)
    approach: card?.basis ?? null,
    poisson_dev: num(wf.poisson_dev) ?? num(metrics.poisson_dev),
    // live key is the literal "picp_0.90"; tolerate underscore variant too
    picp: num(metrics['picp_0.90']) ?? num(metrics.picp_0_90) ?? num(metrics.picp),
    pai: num(wf.pai) ?? num(metrics.pai),
    precision_at_k: num(wf.precision_at_k) ?? num(metrics.precision_at_k),
    beats_all_baselines: beats,
    n_corridors: num(metrics.n_corridors),
    n_dates: num(metrics.n_dates),
    n_folds: num(wf.n_folds),
    baselines,
    statement: card?.statement ?? null,
  }
}
