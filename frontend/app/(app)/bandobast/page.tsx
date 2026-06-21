'use client'

import dynamic from 'next/dynamic'
import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { BANDOBAST_VENUES } from '@/config/presets'
import { api } from '@/lib/api/client'
import { barricadeZoneRows, formatBandobastOrder } from '@/lib/bandobast-format'
import { useShiftContext } from '@/hooks/use-shift-context'
import { PillButton } from '@/components/coinbase/primitives'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { AdvisoryPreview } from '@/components/advisory/advisory-preview'
import type { BandobastRes } from '@/types/api'
import type { ShiftId } from '@/types/domain'

const MapCanvas = dynamic(() => import('@/components/map/map-canvas').then((m) => m.MapCanvas), {
  ssr: false,
  loading: () => (
    <div
      className="h-full min-h-0 rounded-lg border border-[#EEF0F3] bg-[#F9FAFB]"
      style={{
        backgroundImage:
          'linear-gradient(#EEF0F3 1px, transparent 1px), linear-gradient(90deg, #EEF0F3 1px, transparent 1px)',
        backgroundSize: '24px 24px',
      }}
    />
  ),
})

const fieldClass =
  'h-9 w-full rounded-lg border border-[#EEF0F3] bg-white px-3 text-sm transition-colors focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]'

const fieldReadonlyClass =
  'h-9 w-full rounded-lg border border-[#EEF0F3] bg-[#F9FAFB] px-3 text-sm text-[#5B616E]'

export default function BandobastPage() {
  const { date, shift } = useShiftContext()
  const [venue, setVenue] = useState(BANDOBAST_VENUES[0].id)
  const [crowd, setCrowd] = useState(25000)
  const [eventType, setEventType] = useState('match')
  const [planShift, setPlanShift] = useState<ShiftId>(shift)
  const [plan, setPlan] = useState<BandobastRes | null>(null)
  const [orderText, setOrderText] = useState('')

  const selected = BANDOBAST_VENUES.find((v) => v.id === venue)!
  const { data: corridors = [] } = useQuery({ queryKey: ['corridors'], queryFn: api.corridors })

  const genMut = useMutation({
    mutationFn: () =>
      api.bandobast({
        event_type: eventType,
        venue_corridor: selected.corridor_id,
        expected_crowd: crowd,
        date,
        shift: planShift,
        venue: selected.label,
      }),
    onSuccess: (res) => {
      setPlan(res)
      setOrderText(res.order_text || formatBandobastOrder(res))
      toast.success('Bandobast order generated via API')
    },
    onError: () => toast.error('Bandobast failed — is backend running?'),
  })

  const draftMut = useMutation({
    mutationFn: () =>
      api.draftOrder({
        context_type: 'bandobast',
        date,
        shift: planShift,
        payload: {
          event_type: eventType,
          venue_name: selected.label,
          venue_corridor: selected.corridor_id,
          expected_crowd: crowd,
          manpower: plan?.manpower,
          diversion: plan?.diversion,
        },
      }),
    onSuccess: (res) => {
      setOrderText(res.order_text)
      toast.success('Draft order generated (F21)', { description: res.title })
    },
    onError: () => toast.error('Draft order failed — is backend running?'),
  })

  const forecast = plan
    ? [{ corridor_id: selected.corridor_id, lambda_point: 4, lambda_upper: 6.5, conf: 0.92, basis: 'LEARNED' }]
    : []

  const officers = plan?.officers_needed ?? plan?.manpower.total_officers ?? 0
  const zones = plan ? barricadeZoneRows(plan) : []
  const venueCorridor = corridors.find((c) => c.id === selected.corridor_id)

  return (
    <PageScaffold
      title="Bandobast Planner"
      subtitle="POST /bandobast — force calculator + NL draft order (HITL)"
      meta={
        <p className="hidden font-mono text-[11px] tabular-nums text-[#9397A0] sm:block">
          {date} · S{planShift}
        </p>
      }
    >
      <div className="flex min-h-0 flex-1 flex-col gap-2.5">
        {plan && (
          <div className="flex shrink-0 flex-wrap gap-2">
            <StatChip label="Officers" value={officers} />
            <StatChip label="Barricade zones" value={zones.length} />
            <StatChip label="Reserve" value={plan.manpower.reserve} />
          </div>
        )}

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-2.5 xl:grid-cols-12">
          <Panel title="Event form" className="xl:col-span-3" bodyClassName="scroll-pane space-y-2.5 p-3">
            <Field label="Event type">
              <select value={eventType} onChange={(e) => setEventType(e.target.value)} className={fieldClass}>
                <option value="match">Cricket match</option>
                <option value="rally">Political rally</option>
                <option value="festival">Festival</option>
              </select>
            </Field>

            <Field label="Venue / corridor">
              <select value={venue} onChange={(e) => setVenue(e.target.value)} className={fieldClass}>
                {BANDOBAST_VENUES.map((v) => (
                  <option key={v.id} value={v.id}>
                    {v.label}
                  </option>
                ))}
              </select>
            </Field>

            <Field label={`Expected crowd · ${crowd.toLocaleString()}`}>
              <input
                type="range"
                min={5000}
                max={300000}
                step={5000}
                value={crowd}
                onChange={(e) => setCrowd(Number(e.target.value))}
                className="w-full accent-[#0052FF]"
              />
            </Field>

            <Field label="Date">
              <input type="date" value={date} readOnly className={fieldReadonlyClass} />
            </Field>

            <Field label="Shift">
              <select
                value={planShift}
                onChange={(e) => setPlanShift(Number(e.target.value) as ShiftId)}
                className={fieldClass}
              >
                <option value={1}>S1 (07:00–14:00)</option>
                <option value={2}>S2 (14:00–22:00)</option>
                <option value={3}>S3 (22:00–06:00)</option>
              </select>
            </Field>

            <div className="flex flex-col gap-1.5 pt-1">
              <PillButton size="sm" className="w-full" onClick={() => genMut.mutate()} disabled={genMut.isPending}>
                {genMut.isPending ? 'Generating…' : 'Generate bandobast order'}
              </PillButton>
              <PillButton
                variant="outline"
                size="sm"
                className="w-full"
                onClick={() => draftMut.mutate()}
                disabled={draftMut.isPending}
              >
                {draftMut.isPending ? 'Drafting…' : 'Draft NL order (F21)'}
              </PillButton>
            </div>
          </Panel>

          <Panel
            title={plan ? selected.label : 'Venue map'}
            meta={
              plan ? (
                <span className="text-[10px] text-[#098551]">Plan ready</span>
              ) : (
                <span className="text-[10px] text-[#9397A0]">Awaiting plan</span>
              )
            }
            className="min-h-[280px] xl:col-span-5"
            bodyClassName="p-2"
          >
            {plan && venueCorridor ? (
              <MapCanvas corridors={[venueCorridor]} forecast={forecast} className="h-full min-h-[240px]" />
            ) : (
              <div className="flex h-full min-h-[240px] items-center justify-center rounded-lg border border-dashed border-[#EEF0F3] bg-[#F9FAFB] px-6 text-center">
                <p className="max-w-xs text-xs leading-relaxed text-[#9397A0]">
                  Fill the form and generate — backend returns manpower, barricades, diversion & staging.
                </p>
              </div>
            )}
          </Panel>

          <div className="scroll-pane flex min-h-0 flex-col gap-2.5 xl:col-span-4">
            {plan ? (
              <>
                <Panel title="Generated order" bodyClassName="space-y-2 p-3">
                  <textarea
                    value={orderText}
                    onChange={(e) => setOrderText(e.target.value)}
                    rows={10}
                    className="w-full resize-y rounded-lg border border-[#EEF0F3] bg-white p-3 font-mono text-xs leading-relaxed text-[#0A0B0D] focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]"
                  />
                  <PillButton
                    variant="dark"
                    size="sm"
                    className="w-full"
                    onClick={() => {
                      const blob = new Blob([orderText], { type: 'text/plain' })
                      const url = URL.createObjectURL(blob)
                      const a = document.createElement('a')
                      a.href = url
                      a.download = `bandobast-${date}-${selected.id}.txt`
                      a.click()
                      toast.success('Order downloaded')
                    }}
                  >
                    Download bandobast order
                  </PillButton>
                </Panel>

                <Panel title="Barricade zones" bodyClassName="space-y-2 p-3 text-xs text-[#5B616E]">
                  <ul className="space-y-1">
                    {zones.map((z) => (
                      <li key={z.id} className="leading-snug">
                        <span className="font-medium text-[#0A0B0D]">{z.id}</span> {z.type} @ {z.location} —{' '}
                        {z.officers} officers, {z.cones} cones
                      </li>
                    ))}
                  </ul>
                  <div className="space-y-0.5 border-t border-[#EEF0F3] pt-2 text-[11px]">
                    <p>Diversion: {plan.diversion?.primary?.join(' → ') ?? '—'}</p>
                    <p>Medical: {plan.medical_notes}</p>
                    <p>Exit: {plan.exit_notes}</p>
                  </div>
                </Panel>

                <AdvisoryPreview orderText={orderText} title="Bandobast public advisory" />
              </>
            ) : (
              <Panel title="Order & zones" bodyClassName="flex min-h-[200px] items-center justify-center p-6">
                <p className="text-center text-xs text-[#9397A0]">
                  Generate a bandobast order to view manpower, barricades, and draft text.
                </p>
              </Panel>
            )}
          </div>
        </div>
      </div>
    </PageScaffold>
  )
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <label className="mb-1 block text-[11px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</label>
      {children}
    </div>
  )
}

function StatChip({ label, value }: { label: string; value: string | number }) {
  return (
    <div className="inline-flex items-center gap-2 rounded-lg border border-[#EEF0F3] bg-white px-3 py-1.5 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
      <span className="font-mono text-base font-bold tabular-nums text-[#0A0B0D]">{value}</span>
      <span className="text-[10px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</span>
    </div>
  )
}