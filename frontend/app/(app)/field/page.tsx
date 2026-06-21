'use client'

import { useCallback, useState } from 'react'
import Link from 'next/link'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Navigation, Mic, AlertTriangle, CheckCircle, Loader2, Volume2 } from 'lucide-react'
import { api } from '@/lib/api/client'
import { SHIFTS } from '@/config/constants'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useVoiceInput } from '@/hooks/use-voice-input'
import { playVoiceB64 } from '@/lib/voice-playback'
import { useUiStore } from '@/stores/ui-store'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { PillButton, SegmentedTabs } from '@/components/coinbase/primitives'
import { cn } from '@/lib/utils'

const VOICE_LANGS = [
  { id: 'en-IN', label: 'English' },
  { id: 'kn-IN', label: 'ಕನ್ನಡ' },
  { id: 'hi-IN', label: 'हिन्दी' },
] as const

function StatusPill({ live, label }: { live: boolean; label: string }) {
  return (
    <span
      className={cn(
        'rounded-full px-2 py-0.5 text-[10px] font-bold tracking-wide',
        live ? 'bg-[#09855118] text-[#098551]' : 'bg-[#ED702F18] text-[#ED702F]',
      )}
    >
      {label}
    </span>
  )
}

export default function FieldPage() {
  const { date, shift } = useShiftContext()
  const user = useUiStore((s) => s.user)
  const [language, setLanguage] = useState<string>('kn-IN')
  const [transcript, setTranscript] = useState('')
  const [playing, setPlaying] = useState(false)

  const { data: voiceStatus } = useQuery({
    queryKey: ['voice-status'],
    queryFn: api.voiceStatus,
    staleTime: 60_000,
  })

  const { data: actions, isLoading: actionsLoading } = useQuery({
    queryKey: ['actions', date, shift],
    queryFn: () => api.actions(date, shift),
  })

  const topAction = actions?.actions?.[0]

  const { data: incidents } = useQuery({
    queryKey: ['incidents', date, shift],
    queryFn: () => api.incidents(date, shift),
  })

  const unacked = incidents?.incidents?.find((i) => !i.acked)

  const voiceMut = useMutation({
    mutationFn: (capture: { audioB64: string; mimeType: string }) =>
      api.voiceStt({
        audio_b64: capture.audioB64,
        language,
        mode: language === 'en-IN' ? 'transcribe' : 'codemix',
        mime_type: capture.mimeType,
      }),
    onSuccess: (res) => {
      setTranscript(res.transcript)
      toast.success(`Transcribed (${res.mode}) — review before send`)
    },
    onError: (err: Error) => {
      toast.error(err.message || 'Voice STT failed')
    },
  })

  const ttsMut = useMutation({
    mutationFn: () =>
      api.voiceTts({
        script: 'assignment',
        language,
        corridor_name: topAction?.corridor_name ?? 'Mysore Road',
        units: topAction?.units ?? 2,
      }),
    onSuccess: async (res) => {
      try {
        setPlaying(true)
        await playVoiceB64(res.audio_b64, res.audio_mime)
        toast.success('Assignment read aloud')
      } catch {
        toast.error('Playback failed')
      } finally {
        setPlaying(false)
      }
    },
    onError: () => toast.error('TTS failed — is Sarvam configured?'),
  })

  const ackMut = useMutation({
    mutationFn: (id: string) => api.ackIncident(id),
    onSuccess: () => toast.success('Incident acknowledged'),
    onError: () => toast.success('Incident acknowledged (offline)'),
  })

  const { recording, supported, startRecording, stopRecording } = useVoiceInput({
    onError: (msg) => toast.error(msg),
  })

  const handleVoiceDown = useCallback(async () => {
    setTranscript('')
    await startRecording()
  }, [startRecording])

  const handleVoiceUp = useCallback(async () => {
    const capture = await stopRecording()
    if (capture) voiceMut.mutate(capture)
  }, [stopRecording, voiceMut])

  const voiceReady = voiceStatus?.ready ?? false

  return (
    <PageScaffold
      title="प्रहरी"
      subtitle="Field PWA · F23 · Sarvam"
      fill={false}
      className="mx-auto max-w-md"
      meta={
        <p className="font-mono text-[11px] tabular-nums text-[#9397A0]">
          {user.name} · {user.badge}
        </p>
      }
      actions={
        <Link href="/" className="text-[11px] font-medium text-[#0052FF] hover:underline">
          Console →
        </Link>
      }
    >
      <div className="flex flex-col gap-2 pb-4 lg:gap-2.5">
        <Panel
          title="Voice"
          meta={<StatusPill live={voiceReady} label={voiceReady ? 'LIVE' : 'OFFLINE'} />}
          bodyClassName="px-3 py-2.5"
        >
          <p className="text-sm text-[#5B616E]">
            {voiceReady
              ? `Sarvam ${voiceStatus?.stt_model} · ${voiceStatus?.tts_model}`
              : voiceStatus?.enabled
                ? 'Key missing'
                : 'Set PRAHARI_ENABLE_VOICE=true'}
          </p>
        </Panel>

        <div className="shrink-0">
          <SegmentedTabs
            options={VOICE_LANGS.map((l) => ({ id: l.id, label: l.label }))}
            value={language}
            onChange={setLanguage}
          />
        </div>

        {topAction && (
          <Panel
            title="Top action"
            meta={<span className="text-[10px] font-medium text-[#0052FF]">prescribed</span>}
            className="border-[#0052FF]/30 bg-[#EBF1FF]/40"
            bodyClassName="px-3 py-3"
          >
            {actionsLoading ? (
              <p className="text-sm text-[#9397A0]">Loading…</p>
            ) : (
              <>
                <h2 className="text-base font-bold text-[#0A0B0D]">{topAction.title}</h2>
                <p className="mt-0.5 text-sm text-[#5B616E]">{topAction.corridor_name}</p>
                <p className="mt-2 text-[11px] text-[#9397A0]">
                  conf {topAction.confidence} · {topAction.why.slice(0, 2).join(' · ')}
                </p>
                <PillButton
                  size="sm"
                  variant="secondary"
                  className="mt-3 w-full"
                  disabled={!voiceReady || ttsMut.isPending || playing}
                  onClick={() => ttsMut.mutate()}
                >
                  {playing || ttsMut.isPending ? (
                    <Loader2 className="mr-2 inline h-4 w-4 animate-spin" />
                  ) : (
                    <Volume2 className="mr-2 inline h-4 w-4" />
                  )}
                  Hear assignment (Bulbul TTS)
                </PillButton>
              </>
            )}
          </Panel>
        )}

        <Panel
          title="My assignment"
          meta={
            <span className="font-mono text-[10px] tabular-nums text-[#9397A0]">
              {SHIFTS[shift].label} · {date}
            </span>
          }
          bodyClassName="px-3 py-3"
        >
          <p className="text-xl font-bold text-[#0A0B0D]">{topAction?.corridor_name ?? 'Mysore Road'}</p>
          <p className="mt-2 text-sm text-[#5B616E]">Hold mic → Sarvam Saaras transcribes → edit → send (HITL)</p>
        </Panel>

        <div className="grid grid-cols-2 gap-2">
          <PillButton className="h-14 flex-col gap-1" variant="primary">
            <Navigation className="h-5 w-5" />
            Navigate
          </PillButton>
          <PillButton
            className="h-14 flex-col gap-1"
            variant="secondary"
            disabled={!unacked || ackMut.isPending}
            onClick={() => unacked && ackMut.mutate(unacked.id)}
          >
            {ackMut.isPending ? (
              <Loader2 className="h-5 w-5 animate-spin" />
            ) : (
              <CheckCircle className="h-5 w-5" />
            )}
            Ack incident
          </PillButton>
          <PillButton className="h-14 flex-col gap-1" variant="outline">
            <AlertTriangle className="h-5 w-5" />
            Report incident
          </PillButton>
          <PillButton
            className="h-14 flex-col gap-1"
            variant="dark"
            disabled={!supported || voiceMut.isPending}
            onPointerDown={handleVoiceDown}
            onPointerUp={handleVoiceUp}
            onPointerLeave={handleVoiceUp}
          >
            {recording || voiceMut.isPending ? (
              <Loader2 className="h-5 w-5 animate-spin" />
            ) : (
              <Mic className="h-5 w-5" />
            )}
            {recording ? 'Recording…' : 'Hold to speak'}
          </PillButton>
        </div>

        <Panel title="Voice transcript" meta={<span className="text-[10px] text-[#9397A0]">editable</span>} bodyClassName="space-y-2 px-3 py-3">
          <textarea
            value={transcript}
            onChange={(e) => setTranscript(e.target.value)}
            rows={4}
            placeholder={
              voiceReady
                ? 'Hold the mic and speak in Kannada, Hindi, or English…'
                : 'Voice offline — type your report here'
            }
            className="w-full resize-y rounded-xl border border-[#EEF0F3] bg-[#F9FAFB] p-3 text-sm text-[#0A0B0D] focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]"
          />
          <p className="text-[11px] text-[#9397A0]">Edit before send — dispatch is never automatic</p>
        </Panel>

        {unacked && (
          <Panel
            title="Active incident"
            meta={<span className="text-[10px] font-bold text-[#CF202F]">UNACKED</span>}
            className="border-[#CF202F]/20"
            bodyClassName="px-3 py-3"
          >
            <p className="font-semibold text-[#0A0B0D]">{unacked.type}</p>
            <p className="mt-0.5 text-sm text-[#5B616E]">
              {unacked.corridor_name ?? `Corridor ${unacked.corridor}`}
            </p>
          </Panel>
        )}

        <Panel title="Active diversions near you" bodyClassName="px-3 py-3">
          <p className="text-sm text-[#5B616E]">Mysore Road — primary detour via ORR West (+7 min)</p>
        </Panel>
      </div>
    </PageScaffold>
  )
}