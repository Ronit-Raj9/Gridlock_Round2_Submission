'use client'

import dynamic from 'next/dynamic'
import { useMemo, useState } from 'react'
import { useQueries, useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'
import { corridorName } from '@/lib/corridor-helpers'
import { bandDataFromCurve, sparklineFromHistory } from '@/lib/sparklines'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useUiStore } from '@/stores/ui-store'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { AssetRow, RiskBadge, SegmentedTabs } from '@/components/coinbase/primitives'
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

const MapCanvas = dynamic(() => import('@/components/map/map-canvas').then((m) => m.MapCanvas), {
  ssr: false,
  loading: () => (
    <div
      className="h-full min-h-0 rounded-xl border border-[#EEF0F3] bg-[#F9FAFB]"
      style={{
        backgroundImage:
          'linear-gradient(#EEF0F3 1px, transparent 1px), linear-gradient(90deg, #EEF0F3 1px, transparent 1px)',
        backgroundSize: '24px 24px',
      }}
    />
  ),
})

export default function ForecastPage() {
  const { date, shift } = useShiftContext()
  const [mode, setMode] = useState<'point' | 'upper'>('upper')
  const [selected, setSelected] = useState(10)
  const setSelectedCorridor = useUiStore((s) => s.setSelectedCorridor)

  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })
  const { data: forecast = [] } = useQuery({ queryKey: ['forecast', date, shift], queryFn: () => api.forecast(date, shift) })
  const { data: hotspots = [] } = useQuery({
    queryKey: ['hotspots', date, shift],
    queryFn: () => api.hotspots(date, shift, 21),
  })

  const { data: validation } = useQuery({ queryKey: ['validation'], queryFn: () => api.validation() })
  const metrics = (validation?.metrics ?? {}) as Record<string, number>

  const rankedForecast = useMemo(() => {
    if (hotspots.length === 0) return forecast
    const order = new Map(hotspots.map((h) => [h.corridor_id, h.rank]))
    return [...forecast].sort((a, b) => (order.get(a.corridor_id) ?? 99) - (order.get(b.corridor_id) ?? 99))
  }, [forecast, hotspots])

  const topIds = useMemo(() => rankedForecast.slice(0, 12).map((f) => f.corridor_id), [rankedForecast])
  const detailQueries = useQueries({
    queries: topIds.map((id) => ({
      queryKey: ['corridor-detail', id, date, shift],
      queryFn: () => api.corridorDetail(id, date, shift),
      staleTime: 120_000,
    })),
  })
  const historyByCorridor = useMemo(() => {
    const map = new Map<number, number[]>()
    topIds.forEach((id, i) => {
      const hist = detailQueries[i]?.data?.history
      if (hist?.length) map.set(id, hist)
    })
    return map
  }, [topIds, detailQueries])

  const { data: selectedDetail } = useQuery({
    queryKey: ['corridor-detail', selected, date, shift],
    queryFn: () => api.corridorDetail(selected, date, shift),
    enabled: selected > 0,
  })

  const bandData = bandDataFromCurve(selectedDetail?.forecast_curve)
  const selectedRow = forecast.find((f) => f.corridor_id === selected)

  return (
    <PageScaffold
      title="Risk Explorer"
      subtitle="LEARNED forecast per corridor × shift with conformal upper bound"
      meta={
        <p className="font-mono text-[11px] tabular-nums text-[#9397A0]">
          {date} · Shift {shift} · {corridors.length} corridors
        </p>
      }
    >
      <div className="grid h-full min-h-0 grid-cols-1 gap-2 lg:gap-2.5 xl:grid-cols-2">
        <Panel title="Risk map" className="min-h-[280px] xl:min-h-0">
          <div className="relative h-full min-h-[280px] p-2">
            <MapCanvas
              corridors={corridors}
              forecast={forecast}
              onCorridorClick={(id) => {
                setSelected(id)
                setSelectedCorridor(id)
              }}
              className="absolute inset-2 h-[calc(100%-1rem)] min-h-[260px]"
            />
          </div>
        </Panel>

        <div className="flex min-h-0 flex-col gap-2 lg:gap-2.5">
          <Panel
            title="Corridors by risk"
            className="min-h-0 flex-1"
            meta={
              <SegmentedTabs
                options={[
                  { id: 'point' as const, label: 'Point' },
                  { id: 'upper' as const, label: 'Upper' },
                ]}
                value={mode}
                onChange={setMode}
              />
            }
            bodyClassName="scroll-pane overflow-y-auto"
          >
            <div className="divide-y divide-[#EEF0F3]">
              {rankedForecast.map((f) => {
                const hotspot = hotspots.find((h) => h.corridor_id === f.corridor_id)
                const hist = historyByCorridor.get(f.corridor_id)
                return (
                  <AssetRow
                    key={f.corridor_id}
                    name={corridorName(corridors, f.corridor_id)}
                    badge={hotspot ? `#${hotspot.rank} hotspot` : mode === 'upper' ? 'λ upper' : 'λ point'}
                    value={(mode === 'upper' ? f.lambda_upper : f.lambda_point).toFixed(2)}
                    delta={`conf ${(f.conf ?? 0.9).toFixed(2)}`}
                    spark={sparklineFromHistory(hist, mode === 'upper' ? f.lambda_upper : f.lambda_point)}
                    selected={selected === f.corridor_id}
                    onClick={() => setSelected(f.corridor_id)}
                  />
                )
              })}
            </div>
          </Panel>

          <Panel
            title={`${corridorName(corridors, selected)} — forecast band`}
            meta={selectedRow ? <RiskBadge lambda={selectedRow.lambda_upper} /> : null}
            bodyClassName="px-3 pb-3"
          >
            <div className="h-40 lg:h-44">
              {bandData.length > 0 ? (
                <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
                  <AreaChart data={bandData}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#EEF0F3" />
                    <XAxis dataKey="hour" tick={{ fontSize: 10 }} />
                    <YAxis tick={{ fontSize: 10 }} />
                    <Tooltip />
                    <Area type="monotone" dataKey="upper" stroke="#CF202F" fill="#CF202F22" name="λ upper" />
                    <Area type="monotone" dataKey="point" stroke="#0052FF" fill="#0052FF22" name="λ point" />
                  </AreaChart>
                </ResponsiveContainer>
              ) : (
                <p className="flex h-full items-center justify-center text-xs text-[#9397A0]">
                  Loading forecast curve from backend…
                </p>
              )}
            </div>
            {selectedDetail?.drivers?.length ? (
              <p className="mt-2 text-[11px] leading-relaxed text-[#5B616E]">
                Drivers: {selectedDetail.drivers.join(' · ')}
              </p>
            ) : null}
          </Panel>

          <Panel title="Model validation" bodyClassName="px-3 py-2">
            <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-[#5B616E]">
              <span>
                Poisson dev{' '}
                <strong className="font-mono text-[#0A0B0D]">
                  {(metrics.poisson_deviance ?? metrics.poisson_dev ?? '—').toString()}
                </strong>
              </span>
              <span>
                PICP <strong className="font-mono text-[#0A0B0D]">{metrics.picp ?? '—'}</strong>
              </span>
              <span>
                PAI <strong className="font-mono text-[#0A0B0D]">{metrics.pai ?? '—'}</strong>
              </span>
            </div>
          </Panel>
        </div>
      </div>
    </PageScaffold>
  )
}