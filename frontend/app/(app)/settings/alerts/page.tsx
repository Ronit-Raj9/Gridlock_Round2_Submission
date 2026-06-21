'use client'

import { useEffect, useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Bell } from 'lucide-react'
import { api } from '@/lib/api/client'
import { PillButton } from '@/components/coinbase/primitives'
import { Panel } from '@/components/layout/page-scaffold'
import type { AlertSettings } from '@/types/api'

function SliderRow({
  label,
  value,
  min,
  max,
  step,
  onChange,
}: {
  label: string
  value: number
  min: number
  max: number
  step: number
  onChange: (v: number) => void
}) {
  return (
    <label className="block text-xs">
      <span className="font-medium text-[#5B616E]">{label}</span>
      <div className="mt-1.5 flex items-center gap-2">
        <input
          type="range"
          min={min}
          max={max}
          step={step}
          value={value}
          onChange={(e) => onChange(Number(e.target.value))}
          className="flex-1 accent-[#0052FF]"
        />
        <span className="w-12 text-right text-xs font-semibold tabular-nums">{value.toFixed(1)}×</span>
      </div>
    </label>
  )
}

export default function AlertSettingsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['alert-settings'],
    queryFn: api.getAlertSettings,
  })

  const [draft, setDraft] = useState<AlertSettings | null>(null)

  useEffect(() => {
    if (data) setDraft(data)
  }, [data])

  const saveMut = useMutation({
    mutationFn: (body: AlertSettings) => api.putAlertSettings(body),
    onSuccess: (res) => {
      setDraft(res)
      toast.success('Alert settings saved')
    },
    onError: () => toast.error('Failed to save alert settings'),
  })

  if (isLoading || !draft) {
    return (
      <Panel bodyClassName="p-3">
        <p className="text-xs text-[#9397A0]">Loading alert settings…</p>
      </Panel>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-[#9397A0]">
        F15 — tiered severity, ack fatigue, anti-alert-fatigue
      </p>

      <Panel
        title="λ ratio thresholds"
        meta={<Bell className="h-3.5 w-3.5 text-[#0052FF]" />}
        bodyClassName="space-y-4 p-3"
      >
        <SliderRow
          label="Watch (λ / median)"
          value={draft.thresholds.watch_ratio}
          min={1.5}
          max={3}
          step={0.1}
          onChange={(v) =>
            setDraft((d) => d && { ...d, thresholds: { ...d.thresholds, watch_ratio: v } })
          }
        />
        <SliderRow
          label="Warning"
          value={draft.thresholds.warning_ratio}
          min={2}
          max={4}
          step={0.1}
          onChange={(v) =>
            setDraft((d) => d && { ...d, thresholds: { ...d.thresholds, warning_ratio: v } })
          }
        />
        <SliderRow
          label="Critical"
          value={draft.thresholds.critical_ratio}
          min={3}
          max={6}
          step={0.1}
          onChange={(v) =>
            setDraft((d) => d && { ...d, thresholds: { ...d.thresholds, critical_ratio: v } })
          }
        />

        <label className="block border-t border-[#EEF0F3] pt-3 text-xs">
          <span className="font-medium text-[#5B616E]">Ack fatigue window (minutes)</span>
          <p className="mb-2 mt-0.5 text-[11px] text-[#9397A0]">
            Suppress duplicate tier alerts for the same corridor within this window.
          </p>
          <input
            type="range"
            min={5}
            max={30}
            step={1}
            value={draft.ack_fatigue_min}
            onChange={(e) => setDraft((d) => d && { ...d, ack_fatigue_min: Number(e.target.value) })}
            className="w-full accent-[#0052FF]"
          />
          <p className="mt-1 text-right text-xs font-semibold tabular-nums">{draft.ack_fatigue_min} min</p>
        </label>

        <div>
          <p className="mb-2 text-xs font-medium text-[#5B616E]">Delivery channels</p>
          <div className="flex flex-wrap gap-1.5">
            {['sse', 'toast', 'whatsapp', 'astram'].map((ch) => {
              const on = draft.channels.includes(ch)
              return (
                <button
                  key={ch}
                  type="button"
                  onClick={() =>
                    setDraft((d) =>
                      d
                        ? {
                            ...d,
                            channels: on ? d.channels.filter((c) => c !== ch) : [...d.channels, ch],
                          }
                        : d,
                    )
                  }
                  className={`h-7 rounded-full border px-2.5 text-[11px] font-medium transition-all ${
                    on
                      ? 'border-[#0052FF] bg-[#0052FF] text-white'
                      : 'border-[#EEF0F3] bg-white text-[#5B616E] hover:bg-[#F9FAFB]'
                  }`}
                >
                  {ch}
                </button>
              )
            })}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-[#EEF0F3] pt-3">
          <PillButton
            size="sm"
            className="h-7 px-3 text-xs"
            onClick={() => saveMut.mutate(draft)}
            disabled={saveMut.isPending}
          >
            {saveMut.isPending ? 'Saving…' : 'Save settings'}
          </PillButton>
          {draft.updated_at && (
            <p className="text-[11px] text-[#9397A0]">
              Last updated {new Date(draft.updated_at).toLocaleString()}
            </p>
          )}
        </div>
      </Panel>
    </div>
  )
}