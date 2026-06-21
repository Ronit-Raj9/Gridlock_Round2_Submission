'use client'

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { Info, X } from 'lucide-react'
import { api } from '@/lib/api/client'
import { parseModelMetrics } from '@/lib/model-metrics'
import { cn } from '@/lib/utils'

/** Compact stat row — renders only when value is present (no fabrication). */
function Stat({ label, value, hint }: { label: string; value: string | null; hint?: string }) {
  if (value == null) return null
  return (
    <div className="flex items-baseline justify-between gap-3 py-1">
      <span className="text-[11px] text-[#5B616E]">{label}</span>
      <span className="font-mono text-[12px] font-semibold tabular-nums text-[#0A0B0D]" title={hint}>
        {value}
      </span>
    </div>
  )
}

/**
 * "ⓘ Model" credibility chip + popover. All numbers come from GET /model-card
 * (real metrics.json). Missing fields are omitted rather than faked.
 */
export function ModelPanel({ className }: { className?: string }) {
  const [open, setOpen] = useState(false)
  const { data: card } = useQuery({
    queryKey: ['model-card'],
    queryFn: api.modelCard,
    staleTime: 5 * 60_000,
  })

  const m = parseModelMetrics(card)
  const dev = m.poisson_dev != null ? m.poisson_dev.toFixed(3) : null
  const baselineStr =
    m.baselines.length && m.baselines.every((b) => b.poisson_dev != null)
      ? m.baselines.map((b) => `${b.label} ${b.poisson_dev!.toFixed(2)}`).join(' · ')
      : null

  return (
    <div className={cn('relative', className)}>
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className={cn(
          'inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium shadow-[0_2px_8px_rgba(10,11,13,0.06)] backdrop-blur-sm transition-colors',
          open
            ? 'border-[#0052FF] bg-[#EBF1FF] text-[#0052FF]'
            : 'border-[#EEF0F3] bg-white/95 text-[#5B616E] hover:text-[#0A0B0D]',
        )}
        aria-expanded={open}
      >
        <Info className="h-3.5 w-3.5" />
        Model
      </button>

      {open && (
        <div className="absolute right-0 top-[calc(100%+8px)] z-30 w-[300px] rounded-2xl border border-[#EEF0F3] bg-white p-4 text-left shadow-[0_8px_28px_rgba(10,11,13,0.12)]">
          <div className="mb-2 flex items-start justify-between gap-2">
            <div>
              <p className="text-[13px] font-bold text-[#0A0B0D]">Forecast model</p>
              <p className="mt-0.5 text-[11px] leading-snug text-[#5B616E]">
                LightGBM-Poisson + conformal · walk-forward backtested
              </p>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="flex h-6 w-6 shrink-0 items-center justify-center rounded-md text-[#9397A0] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]"
              aria-label="Close"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>

          <div className="rounded-xl bg-[#F9FAFB] px-3 py-2">
            <Stat label="Poisson deviance" value={dev} hint="lower is better" />
            {baselineStr && (
              <p className="-mt-0.5 mb-1 text-right text-[10px] text-[#9397A0]">vs {baselineStr}</p>
            )}
            <Stat label="PICP @90%" value={m.picp != null ? `${(m.picp * 100).toFixed(1)}%` : null} />
            <Stat label="PAI" value={m.pai != null ? m.pai.toFixed(2) : null} />
            <Stat
              label="Precision@K"
              value={m.precision_at_k != null ? `${(m.precision_at_k * 100).toFixed(1)}%` : null}
            />
          </div>

          {m.beats_all_baselines && (
            <p className="mt-2 inline-flex items-center gap-1 rounded-full bg-[#E8F5EE] px-2 py-0.5 text-[10px] font-semibold text-[#098551]">
              Beats all baselines on Poisson-dev
            </p>
          )}

          <div className="mt-3 space-y-1.5 border-t border-[#EEF0F3] pt-3 text-[11px] leading-snug text-[#5B616E]">
            {(m.n_corridors != null || m.n_dates != null) && (
              <p>
                Trained on ASTraM 2023-11 → 2024-04
                {m.n_corridors != null && ` · ${m.n_corridors} corridors`}
                {m.n_dates != null && ` · ${m.n_dates} days`}
              </p>
            )}
            <p>
              <span className="font-semibold text-[#0052FF]">LEARNED</span> = forecast ·{' '}
              <span className="font-semibold text-[#0A0B0D]">PRESCRIBED</span> = placement / diversion
            </p>
            <p className="font-medium text-[#0A0B0D]">
              {m.statement ?? 'Predicts roads / corridors — never persons.'}
            </p>
          </div>
        </div>
      )}
    </div>
  )
}
