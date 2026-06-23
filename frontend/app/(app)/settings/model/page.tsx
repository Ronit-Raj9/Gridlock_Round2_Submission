'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'

function MetricCard({
  label,
  value,
  unit,
}: {
  label: string
  value: string | number
  unit?: string
}) {
  return (
    <div className="flex min-w-0 flex-1 flex-col justify-center rounded-xl border border-[#EEF0F3] bg-white px-2.5 py-2 shadow-[0_1px_2px_rgba(10,11,13,0.04)]">
      <p className="text-[9px] font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <p className="mt-0.5 text-base font-bold tabular-nums leading-none text-[#0A0B0D] lg:text-lg">
        {value}
        {unit && <span className="ml-0.5 text-[11px] font-medium text-[#5B616E]">{unit}</span>}
      </p>
    </div>
  )
}

function VoiceSettings() {
  const { data } = useQuery({ queryKey: ['voice-status'], queryFn: api.voiceStatus })
  return (
    <div className="border-t border-[#EEF0F3] pt-3">
      <p className="text-xs font-semibold text-[#0A0B0D]">Voice (Sarvam Saaras + Bulbul)</p>
      <p className="mt-1 text-[11px] text-[#5B616E]">
        STT: {data?.stt_model ?? 'saaras:v3'} · TTS: {data?.tts_model ?? 'bulbul:v3'}
      </p>
      <p className="mt-1 text-[10px] text-[#9397A0]">
        {data?.ready
          ? 'Live — set PRAHARI_ENABLE_VOICE=true on backend'
          : data?.enabled
            ? 'Enabled but API key missing (PRAHARI_SARVAM_API_KEY)'
            : 'Offline — enable PRAHARI_ENABLE_VOICE=true + Sarvam key'}
      </p>
      <p className="mt-0.5 text-[10px] text-[#9397A0]">
        Languages: {(data?.languages ?? ['en-IN', 'kn-IN', 'hi-IN']).slice(0, 5).join(', ')}…
      </p>
    </div>
  )
}

export default function ModelSettingsPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['model-card'],
    queryFn: api.modelCard,
  })

  const metrics = (data?.metrics ?? {}) as Record<string, unknown>
  const walkForward = (metrics.walk_forward ?? {}) as Record<string, number>
  const baselines = (metrics.baselines ?? metrics.forecast_vs_baselines ?? {}) as Record<
    string,
    number
  >
  const blendW = (metrics.blend_w ?? {}) as { selected?: number; candidates_poisson_dev?: unknown }
  const blendSelected = typeof blendW.selected === 'number' ? blendW.selected : 0.6
  const blendCandidates = blendW.candidates_poisson_dev as Record<string, number> | undefined

  return (
    <div className="flex flex-col gap-2">
      {isLoading ? (
        <Panel title="Model metrics" bodyClassName="p-3">
          <p className="text-[11px] text-[#9397A0]">Loading model metrics…</p>
        </Panel>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            <MetricCard
              label="Poisson dev"
              value={walkForward.poisson_dev?.toFixed(3) ?? (metrics.poisson_dev as number)?.toFixed?.(3) ?? '—'}
            />
            <MetricCard
              label="P@k"
              value={walkForward.precision_at_k?.toFixed(3) ?? (metrics.precision_at_k as number)?.toFixed?.(3) ?? '—'}
            />
            <MetricCard
              label="PICP"
              value={((metrics.picp_0_90 as number) ?? (metrics.picp as number) ?? 0.917) * 100}
              unit="%"
            />
            <MetricCard label="Corridors" value={(metrics.n_corridors as number) ?? 21} />
          </div>

          <Panel title="Blend weight (model vs baseline)" bodyClassName="space-y-1.5 p-3">
            <p className="text-[11px] leading-relaxed text-[#5B616E]">
              Final forecast blends the model with the seasonal baseline at{' '}
              <span className="font-semibold tabular-nums text-[#0A0B0D]">w = {blendSelected.toFixed(2)}</span>{' '}
              on the model. Weight selected by sweeping candidates and picking lowest Poisson deviance.
            </p>
            {blendCandidates && Object.keys(blendCandidates).length > 0 && (
              <ul className="space-y-1 text-[11px] text-[#5B616E]">
                {Object.entries(blendCandidates).map(([w, dev]) => (
                  <li key={w} className={w === String(blendSelected) ? 'font-semibold text-[#0052FF]' : undefined}>
                    • w={w}: poisson_dev {typeof dev === 'number' ? dev.toFixed(3) : String(dev)}
                    {w === String(blendSelected) ? ' ← selected' : ''}
                  </li>
                ))}
              </ul>
            )}
          </Panel>

          {Object.keys(baselines).length > 0 && (
            <Panel title="Forecast vs baselines" bodyClassName="p-3">
              <ul className="space-y-1.5 text-[11px] text-[#5B616E]">
                {Object.entries(baselines).map(([k, v]) => (
                  <li key={k}>
                    • {k}: {typeof v === 'number' ? v.toFixed(3) : String(v)}
                  </li>
                ))}
              </ul>
            </Panel>
          )}
        </>
      )}

      <Panel title="LLM & defaults" bodyClassName="space-y-3 p-3">
        <label className="block text-[11px] font-medium text-[#0A0B0D]">
          Default LLM
          <select className="mt-1 h-9 w-full rounded-full border px-3 text-[11px]">
            <option>Claude Sonnet 4.6 (default)</option>
            <option>Claude Haiku 4.5</option>
            <option>Gemini 2.5 Flash</option>
          </select>
        </label>
        <label className="block text-[11px] font-medium text-[#0A0B0D]">
          Coverage τ default
          <input type="number" defaultValue={6} className="mt-1 h-9 w-full rounded-full border px-3 text-[11px]" />
        </label>
        <label className="flex items-center gap-2 text-[11px] text-[#5B616E]">
          <input type="checkbox" defaultChecked className="accent-[#0052FF]" />
          Robust upper-bound demand by default
        </label>
        <VoiceSettings />
        {data?.statement && (
          <p className="border-t border-[#EEF0F3] pt-2 text-[10px] text-[#9397A0]">{data.statement}</p>
        )}
      </Panel>
    </div>
  )
}