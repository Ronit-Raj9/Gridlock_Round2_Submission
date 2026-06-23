'use client'

import Link from 'next/link'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { TierBadge } from '@/components/coinbase/primitives'
import { LessonCard, type Lesson } from '@/components/post-event/lesson-card'
import { ReliabilityDiagram } from '@/components/post-event/reliability-diagram'
import { usePostEvent } from '@/hooks/use-post-event'
import { useCalibration } from '@/hooks/use-calibration'
import { cn } from '@/lib/utils'

function MetricCard({ label, value, hint, accent }: { label: string; value: string; hint?: string; accent?: string }) {
  return (
    <div className="flex min-w-0 flex-1 flex-col justify-center rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className={cn('mt-0.5 text-base font-bold tabular-nums leading-none text-[#0A0B0D] lg:text-lg', accent)}>{value}</p>
      {hint && <p className="mt-1 text-[10px] text-[#9397A0]">{hint}</p>}
    </div>
  )
}

const num = (v: number | null | undefined, d = 2) => (v == null || Number.isNaN(v) ? '—' : v.toFixed(d))

interface CorridorForecast {
  corridor_id?: number | string
  name?: string
  mae?: number
  bias?: number
}
interface CauseSeverity {
  event_cause?: string
  under_rate?: number
}
interface CorridorClearance {
  corridor_id?: number | string
  name?: string
  mae_min?: number
}
interface CauseClearance {
  event_cause?: string
  bias_min?: number
}
interface PostEventReport {
  forecast?: {
    overall?: { mae?: number; bias?: number; rank_calibration_spearman?: number }
    per_corridor?: CorridorForecast[]
    under_forecast_corridors?: CorridorForecast[]
    over_forecast_corridors?: CorridorForecast[]
  }
  severity?: {
    overall?: { accuracy?: number; f1_macro?: number; under_rate?: number; over_rate?: number }
    by_event_cause?: CauseSeverity[]
  }
  clearance?: {
    overall?: { n_labelled?: number; mae_min?: number; bias_min?: number }
    worst_corridors?: CorridorClearance[]
    by_cause?: CauseClearance[]
  }
  lessons?: Lesson[]
}

export default function PostEventPage() {
  const { data } = usePostEvent() as { data?: PostEventReport }
  const { data: calib } = useCalibration()

  const forecast = data?.forecast
  const severity = data?.severity
  const clearance = data?.clearance
  const lessons: Lesson[] = (data?.lessons ?? []).slice().sort((a, b) => a.rank - b.rank)

  const perCorridor = forecast?.per_corridor ?? []
  const under = forecast?.under_forecast_corridors ?? []
  const over = forecast?.over_forecast_corridors ?? []
  const underSet = new Set(under.map((c) => c.corridor_id ?? c.name))
  const overSet = new Set(over.map((c) => c.corridor_id ?? c.name))

  const byCause = severity?.by_event_cause ?? []
  const worst = (clearance?.worst_corridors ?? []).slice(0, 5)
  const clrByCause = clearance?.by_cause ?? []

  return (
    <PageScaffold
      title="After-Action / Post-Event Learning"
      subtitle="Forecast · severity · clearance reconciliation + ranked lessons (PS2)"
      actions={
        <Link href="/settings/transparency" className="text-[11px] font-medium text-[#0052FF] hover:underline">
          Model card →
        </Link>
      }
    >
      <div className="scroll-pane flex min-h-0 flex-1 flex-col gap-2 overflow-y-auto lg:gap-2.5">
        {/* Honesty banner — post-event metrics, NOT CV */}
        <div className="shrink-0 rounded-xl border border-[#1A1D21] bg-[#0A0B0D] px-3 py-3 text-white shadow-[0_1px_2px_rgba(10,11,13,0.04)] lg:px-4">
          <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">
            Honest post-event reconciliation (actuals vs forecast — not cross-validation)
          </p>
          <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <p className="text-xl font-bold tabular-nums lg:text-2xl">
              Clearance MAE {num(clearance?.overall?.mae_min, 0)}m
            </p>
            <p className="text-base font-semibold tabular-nums text-[#9397A0] lg:text-lg">
              bias {num(clearance?.overall?.bias_min, 1)}m · {clearance?.overall?.n_labelled ?? '—'} labelled events
            </p>
          </div>
        </div>

        <div className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4 lg:gap-2.5">
          <MetricCard label="Forecast MAE" value={num(forecast?.overall?.mae, 3)} hint={`bias ${num(forecast?.overall?.bias, 3)}`} />
          <MetricCard
            label="Rank calibration ρ"
            value={num(forecast?.overall?.rank_calibration_spearman, 3)}
            hint="spearman"
          />
          <MetricCard
            label="Severity accuracy"
            value={severity?.overall?.accuracy != null ? `${(severity.overall.accuracy * 100).toFixed(1)}%` : '—'}
            hint={`F1 ${num(severity?.overall?.f1_macro, 3)}`}
          />
          <MetricCard
            label="Severity under/over"
            value={`${num(severity?.overall?.under_rate, 2)}/${num(severity?.overall?.over_rate, 2)}`}
            hint="under-call risk"
            accent="text-[#E0531F]"
          />
        </div>

        {/* Forecast reconciliation */}
        <Panel
          title="Forecast reconciliation — per corridor"
          meta={<span className="font-mono text-[10px] text-[#9397A0]">{perCorridor.length} corridors</span>}
          bodyClassName="scroll-pane max-h-72 overflow-auto"
        >
          <table className="w-full min-w-[480px] text-sm">
            <thead className="sticky top-0 bg-white">
              <tr className="border-b border-[#EEF0F3] text-left text-[11px] text-[#9397A0]">
                <th className="px-3 py-2 font-medium">Corridor</th>
                <th className="px-3 py-2 font-medium">MAE</th>
                <th className="px-3 py-2 font-medium">Bias</th>
                <th className="px-3 py-2 font-medium">Flag</th>
              </tr>
            </thead>
            <tbody>
              {perCorridor.map((row, i) => {
                const id = row.corridor_id ?? row.name ?? i
                const isUnder = underSet.has(row.corridor_id ?? row.name)
                const isOver = overSet.has(row.corridor_id ?? row.name)
                return (
                  <tr key={id} className="border-b border-[#F9FAFB] last:border-b-0">
                    <td className="px-3 py-2 font-medium text-[#0A0B0D]">{row.name ?? `Corridor ${row.corridor_id}`}</td>
                    <td className="px-3 py-2 font-mono tabular-nums text-[#0A0B0D]">{num(row.mae, 3)}</td>
                    <td
                      className={cn(
                        'px-3 py-2 font-mono tabular-nums',
                        (row.bias ?? 0) < 0 ? 'text-[#CF202F]' : (row.bias ?? 0) > 0 ? 'text-[#098551]' : 'text-[#5B616E]',
                      )}
                    >
                      {num(row.bias, 3)}
                    </td>
                    <td className="px-3 py-2">
                      {isUnder ? (
                        <span className="rounded-full bg-[#FFF0F0] px-2 py-0.5 text-[10px] font-bold text-[#CF202F]">UNDER</span>
                      ) : isOver ? (
                        <span className="rounded-full bg-[#FFF4EC] px-2 py-0.5 text-[10px] font-bold text-[#E0531F]">OVER</span>
                      ) : (
                        <span className="text-[10px] text-[#9397A0]">ok</span>
                      )}
                    </td>
                  </tr>
                )
              })}
              {perCorridor.length === 0 && (
                <tr>
                  <td colSpan={4} className="px-3 py-6 text-center text-[12px] text-[#9397A0]">
                    No corridor reconciliation yet
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </Panel>

        <div className="grid min-h-0 grid-cols-1 gap-2 lg:grid-cols-2 lg:gap-2.5">
          {/* Severity reconciliation */}
          <Panel
            title="Severity reconciliation — under-call by cause"
            meta={<span className="text-[10px] text-[#9397A0]">acc {severity?.overall?.accuracy != null ? `${(severity.overall.accuracy * 100).toFixed(0)}%` : '—'}</span>}
            bodyClassName="scroll-pane max-h-72 overflow-auto px-3"
          >
            {byCause.map((c, i) => (
              <div key={c.event_cause ?? i} className="flex items-center justify-between border-b border-[#F9FAFB] py-2 text-sm last:border-b-0">
                <span className="truncate font-medium text-[#0A0B0D]">{c.event_cause ?? 'unknown'}</span>
                <div className="flex items-center gap-3">
                  <span className="font-mono text-xs tabular-nums text-[#E0531F]">
                    under {c.under_rate != null ? `${(c.under_rate * 100).toFixed(0)}%` : '—'}
                  </span>
                  <TierBadge tier={(c.under_rate ?? 0) >= 0.3 ? 'critical' : (c.under_rate ?? 0) >= 0.15 ? 'warning' : 'watch'} />
                </div>
              </div>
            ))}
            {byCause.length === 0 && <p className="py-6 text-center text-[12px] text-[#9397A0]">No severity reconciliation</p>}
          </Panel>

          {/* Clearance reconciliation */}
          <Panel
            title="Clearance reconciliation — worst 5 corridors"
            meta={<span className="font-mono text-[10px] text-[#9397A0]">MAE {num(clearance?.overall?.mae_min, 0)}m</span>}
            bodyClassName="scroll-pane max-h-72 overflow-auto px-3"
          >
            {worst.map((c, i) => (
              <div key={c.corridor_id ?? c.name ?? i} className="flex items-center justify-between border-b border-[#F9FAFB] py-2 text-sm last:border-b-0">
                <span className="truncate font-medium text-[#0A0B0D]">{c.name ?? `Corridor ${c.corridor_id}`}</span>
                <span className="font-mono text-xs tabular-nums text-[#CF202F]">{num(c.mae_min, 0)}m</span>
              </div>
            ))}
            {clrByCause.length > 0 && (
              <div className="mt-2 border-t border-[#EEF0F3] pt-2">
                <p className="mb-1 text-[10px] font-medium uppercase tracking-wide text-[#9397A0]">Bias by cause</p>
                <div className="flex flex-wrap gap-1.5">
                  {clrByCause.map((c, i) => (
                    <span key={c.event_cause ?? i} className="rounded-full bg-[#F9FAFB] px-2 py-0.5 text-[10px] text-[#5B616E]">
                      {c.event_cause ?? '—'}{' '}
                      <span className="font-mono tabular-nums text-[#0A0B0D]">{num(c.bias_min, 0)}m</span>
                    </span>
                  ))}
                </div>
              </div>
            )}
            {worst.length === 0 && <p className="py-6 text-center text-[12px] text-[#9397A0]">No clearance labels yet</p>}
          </Panel>
        </div>

        {/* Calibration reliability */}
        <Panel title="Calibration reliability (recalibrated forecast)" bodyClassName="p-3" className="min-h-[260px]">
          <ReliabilityDiagram
            data={{
              bin_table: calib?.bin_table ?? [],
              bin_mae_before: calib?.bin_mae_before,
              bin_mae_after: calib?.bin_mae_after,
              slope_before: calib?.slope_before,
              slope_after: calib?.slope_after,
            }}
          />
        </Panel>

        {/* Lessons feed */}
        <Panel
          title="Post-event learning — ranked lessons"
          meta={<span className="font-mono text-[10px] text-[#9397A0]">{lessons.length} lessons</span>}
          bodyClassName="p-3"
        >
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {lessons.map((l) => (
              <LessonCard key={l.rank} lesson={l} />
            ))}
          </div>
          {lessons.length === 0 && (
            <p className="py-6 text-center text-[12px] text-[#9397A0]">No lessons generated for this window</p>
          )}
        </Panel>
      </div>
    </PageScaffold>
  )
}
