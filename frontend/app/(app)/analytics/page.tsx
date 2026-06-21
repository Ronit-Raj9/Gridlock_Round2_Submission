'use client'

import Link from 'next/link'
import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'
import { metricsFromValidation } from '@/lib/validation-metrics'
import { useShiftContext } from '@/hooks/use-shift-context'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { TierBadge } from '@/components/coinbase/primitives'
import { cn } from '@/lib/utils'
import { Bar, BarChart, CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

function MetricCard({
  label,
  value,
  hint,
  accent,
}: {
  label: string
  value: string
  hint?: string
  accent?: string
}) {
  return (
    <div className="flex min-w-0 flex-1 flex-col justify-center rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className={cn('mt-0.5 text-base font-bold tabular-nums leading-none text-[#0A0B0D] lg:text-lg', accent)}>
        {value}
      </p>
      {hint && <p className="mt-1 text-[10px] text-[#9397A0]">{hint}</p>}
    </div>
  )
}

export default function AnalyticsPage() {
  const { date, shift } = useShiftContext()

  const { data: validation } = useQuery({
    queryKey: ['validation'],
    queryFn: () => api.validation(),
  })

  const { data: modelCard } = useQuery({
    queryKey: ['model-card'],
    queryFn: () => api.modelCard(),
  })

  const { data: hawkes } = useQuery({
    queryKey: ['hawkes', date, shift],
    queryFn: () => api.hawkes(date, shift),
  })

  const metrics = metricsFromValidation(validation, modelCard)
  const ablation = validation?.forecast_vs_baselines ?? []
  const allocation = validation?.allocation_pareto ?? []

  const kpiTrend = allocation
    .filter((a) => ['optimized', 'no_action', 'random', 'volume'].includes(a.method))
    .map((a, i) => ({
      week: a.method,
      coverage: a.coverage_pct,
      resp: a.exp_resp_min,
      idx: i,
    }))

  const optimizedCov = metrics.optimized_coverage ?? 0
  const noActionCov = metrics.no_action_coverage ?? 0
  const optimizedResp = metrics.optimized_resp ?? 0
  const noActionResp = metrics.no_action_resp ?? 0
  const covDelta = optimizedCov - noActionCov
  const respDelta = noActionResp - optimizedResp

  const hawkesFlags = hawkes?.flags.filter((f) => f.flag) ?? []

  return (
    <PageScaffold
      title="Analytics"
      subtitle="Outcomes + model honesty for seniors"
      meta={
        <p className="font-mono text-[11px] tabular-nums text-[#9397A0]">
          {date} · Shift {shift}
        </p>
      }
      actions={
        <Link
          href="/settings/transparency"
          className="text-[11px] font-medium text-[#0052FF] hover:underline"
        >
          Model card →
        </Link>
      }
    >
      <div className="scroll-pane flex min-h-0 flex-1 flex-col gap-2 lg:gap-2.5">
        <div className="shrink-0 rounded-xl border border-[#1A1D21] bg-[#0A0B0D] px-3 py-3 text-white shadow-[0_1px_2px_rgba(10,11,13,0.04)] lg:px-4">
          <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">With vs without Praharī</p>
          <div className="mt-2 flex flex-wrap items-baseline gap-x-4 gap-y-1">
            <p className="text-xl font-bold tabular-nums lg:text-2xl">
              {optimizedCov.toFixed(1)}% coverage
              <span className="ml-2 text-base font-semibold text-[#098551] lg:text-lg">
                ↑{covDelta.toFixed(1)}
              </span>
            </p>
            <p className="text-base font-semibold tabular-nums lg:text-lg">
              {optimizedResp.toFixed(1)}m response
              <span className="ml-2 text-sm font-semibold text-[#098551]">↓{respDelta.toFixed(1)}m</span>
            </p>
          </div>
        </div>

        <div className="grid shrink-0 grid-cols-2 gap-2 sm:grid-cols-4 lg:gap-2.5">
          <MetricCard label="Optimized coverage" value={`${optimizedCov.toFixed(1)}%`} hint={`+${covDelta.toFixed(1)} vs BAU`} />
          <MetricCard
            label="Optimized response"
            value={`${optimizedResp.toFixed(1)}m`}
            hint={`−${respDelta.toFixed(1)}m vs BAU`}
          />
          <MetricCard
            label="PICP"
            value={metrics.picp != null ? metrics.picp.toFixed(3) : '—'}
            hint="conformal coverage"
          />
          <MetricCard
            label="Poisson dev"
            value={metrics.poisson_dev?.toFixed(3) ?? '—'}
            hint="forecast quality"
          />
        </div>

        <div className="grid min-h-0 grid-cols-1 gap-2 lg:grid-cols-2 lg:gap-2.5">
          <Panel title="Allocation pareto" bodyClassName="p-3">
            <ResponsiveContainer width="100%" height={220}>
              <LineChart data={kpiTrend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EEF0F3" />
                <XAxis dataKey="week" tick={{ fontSize: 10, fill: '#9397A0' }} />
                <YAxis yAxisId="left" tick={{ fontSize: 10, fill: '#9397A0' }} />
                <YAxis yAxisId="right" orientation="right" tick={{ fontSize: 10, fill: '#9397A0' }} />
                <Tooltip />
                <Line yAxisId="left" type="monotone" dataKey="coverage" stroke="#0052FF" strokeWidth={2} dot={false} />
                <Line yAxisId="right" type="monotone" dataKey="resp" stroke="#ED702F" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          </Panel>

          <Panel
            title="Forecast vs baselines"
            meta={<span className="text-[10px] text-[#9397A0]">Poisson dev</span>}
            bodyClassName="p-3"
          >
            <ResponsiveContainer width="100%" height={220}>
              <BarChart data={ablation}>
                <CartesianGrid strokeDasharray="3 3" stroke="#EEF0F3" />
                <XAxis dataKey="method" tick={{ fontSize: 10, fill: '#9397A0' }} />
                <YAxis domain={[0, 2]} tick={{ fontSize: 10, fill: '#9397A0' }} />
                <Tooltip />
                <Bar dataKey="poisson_dev" fill="#0052FF" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
            <div className="mt-2 flex flex-wrap gap-3 border-t border-[#EEF0F3] pt-2 text-[11px] text-[#5B616E]">
              <span>
                PICP <span className="font-mono tabular-nums text-[#0A0B0D]">{metrics.picp != null ? metrics.picp.toFixed(3) : '—'}</span>
              </span>
              <span>
                PAI <span className="font-mono tabular-nums text-[#0A0B0D]">{metrics.pai != null ? metrics.pai.toFixed(3) : '—'}</span>
              </span>
              <span>
                P@5 <span className="font-mono tabular-nums text-[#0A0B0D]">{metrics.precision_at_k != null ? metrics.precision_at_k.toFixed(3) : '—'}</span>
              </span>
            </div>
          </Panel>
        </div>

        {validation?.face_validity_hits && validation.face_validity_hits.length > 0 && (
          <Panel
            title="Face validity vs known chokepoints"
            meta={<span className="font-mono text-[10px] text-[#9397A0]">{validation.face_validity_hits.length} corridors</span>}
            bodyClassName="scroll-pane overflow-x-auto overflow-y-auto"
          >
            <table className="w-full min-w-[480px] text-sm">
              <thead className="sticky top-0 bg-white">
                <tr className="border-b border-[#EEF0F3] text-left text-[11px] text-[#9397A0]">
                  <th className="px-3 py-2 font-medium">Rank</th>
                  <th className="px-3 py-2 font-medium">Corridor</th>
                  <th className="px-3 py-2 font-medium">λ upper</th>
                  <th className="px-3 py-2 font-medium">Chokepoint</th>
                </tr>
              </thead>
              <tbody>
                {validation.face_validity_hits.map((row) => (
                  <tr key={row.corridor_id} className="border-b border-[#F9FAFB] last:border-b-0">
                    <td className="px-3 py-2 tabular-nums text-[#5B616E]">{row.rank}</td>
                    <td className="px-3 py-2 font-medium text-[#0A0B0D]">{row.name}</td>
                    <td className="px-3 py-2 font-mono tabular-nums text-[#0A0B0D]">{row.mean_lambda_upper.toFixed(2)}</td>
                    <td className="px-3 py-2 text-[#5B616E]">
                      {row.hosts_known_chokepoint ?? (row.name_matches_chokepoint ? 'match' : '—')}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        )}

        {hawkesFlags.length > 0 && (
          <Panel
            title="Hawkes cascade flags"
            meta={<span className="text-[10px] font-medium text-[#ED702F]">F8</span>}
            bodyClassName="divide-y divide-[#F9FAFB] px-3"
          >
            {hawkesFlags.slice(0, 6).map((f) => (
              <div key={f.corridor_id} className="flex items-center justify-between py-2.5 text-sm">
                <span className="font-medium text-[#0A0B0D]">{f.corridor_name ?? `Corridor ${f.corridor_id}`}</span>
                <div className="flex items-center gap-2">
                  <span className="font-mono text-xs tabular-nums text-[#ED702F]">{(f.cascade_risk * 100).toFixed(0)}%</span>
                  <TierBadge tier={f.cascade_risk >= 0.75 ? 'critical' : 'warning'} />
                </div>
              </div>
            ))}
          </Panel>
        )}

        <Panel title="Fairness & transparency" bodyClassName="px-3 py-3">
          <p className="text-sm leading-relaxed text-[#5B616E]">
            Poisson dev{' '}
            <span className="font-mono tabular-nums text-[#0A0B0D]">{metrics.poisson_dev?.toFixed(3) ?? '—'}</span> ·{' '}
            {validation?.statement ?? modelCard?.statement ?? 'predicts roads/junctions/corridors — never persons'} · DPDP
            in-region
          </p>
          <Link href="/settings/transparency" className="mt-2 inline-block text-[11px] font-medium text-[#0052FF] hover:underline">
            View full model card →
          </Link>
        </Panel>
      </div>
    </PageScaffold>
  )
}