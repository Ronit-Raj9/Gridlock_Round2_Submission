'use client'

import { useCallback, useEffect, useState } from 'react'
import Link from 'next/link'
import { useRouter } from 'next/navigation'
import { useMutation, useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Navigation, Mic, AlertTriangle, CheckCircle, Loader2, Volume2 } from 'lucide-react'
import { api } from '@/lib/api/client'
import { SHIFTS } from '@/config/constants'
import { useShiftContext } from '@/hooks/use-shift-context'
import { useVoiceInput } from '@/hooks/use-voice-input'
import { useHoldToTalk } from '@/hooks/use-hold-to-talk'
import { useVoiceTurn } from '@/hooks/use-voice-turn'
import { playVoiceB64, stopVoicePlayback } from '@/lib/voice-playback'
import { useUiStore } from '@/stores/ui-store'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { PillButton, SegmentedTabs } from '@/components/coinbase/primitives'
import { VoiceConfirmBar } from '@/components/voice/voice-confirm-bar'
import { cn } from '@/lib/utils'

const SESSION_KEY = 'prahari-field-voice-session-id'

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

/** F10 contract: speaking + stopSpeaking on useVoiceTurn (fallback until landed). */
function voiceTurnPlayback(voiceTurn: ReturnType<typeof useVoiceTurn>) {
  const ext = voiceTurn as ReturnType<typeof useVoiceTurn> & {
    speaking?: boolean
    stopSpeaking?: () => void
  }
  return {
    speaking: ext.speaking ?? false,
    stopSpeaking: ext.stopSpeaking ?? stopVoicePlayback,
  }
}

export default function FieldPage() {
  const router = useRouter()
  const { date, shift } = useShiftContext()
  const user = useUiStore((s) => s.user)
  const setSelectedIncident = useUiStore((s) => s.setSelectedIncident)
  const [language, setLanguage] = useState<string>('kn-IN')
  const [editedTranscript, setEditedTranscript] = useState('')
  const [assignmentPlaying, setAssignmentPlaying] = useState(false)

  const voiceTurn = useVoiceTurn({
    sessionKey: SESSION_KEY,
    confirmMode: 'full',
    router,
    language,
  })

  const {
    processTurn,
    busy,
    transcript,
    speakText,
    confirmPrompt,
    pendingCmd,
    applyConfirm,
    cancelConfirm,
    dataAsOf,
  } = voiceTurn

  const { speaking, stopSpeaking } = voiceTurnPlayback(voiceTurn)
  const isSpeaking = speaking || assignmentPlaying

  useEffect(() => {
    setEditedTranscript(transcript)
  }, [transcript])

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

  const ttsMut = useMutation({
    mutationFn: () =>
      api.voiceTts({
        script: 'assignment',
        language,
        corridor_name: topAction?.corridor_name ?? 'Mysore Road',
        units: topAction?.units ?? 2,
      }),
    onSuccess: async (res) => {
      stopVoicePlayback()
      setAssignmentPlaying(true)
      try {
        await playVoiceB64(res.audio_b64, res.audio_mime)
        toast.success('Assignment read aloud')
      } catch {
        toast.error('Playback failed')
      } finally {
        setAssignmentPlaying(false)
      }
    },
    onError: () => toast.error('TTS failed — is Sarvam configured?'),
  })

  const ackMut = useMutation({
    mutationFn: (id: string) => api.ackIncident(id),
    onSuccess: () => toast.success('Incident acknowledged'),
    onError: () => toast.success('Incident acknowledged (offline)'),
  })

  const voiceReady = voiceStatus?.ready ?? false
  const voiceEnabled = voiceStatus?.enabled ?? false

  const { recording, supported, startRecording, stopRecording } = useVoiceInput({
    onError: (msg) => toast.error(msg),
  })

  const { onPointerDown, onPointerUp, onPointerLeave, onPointerCancel } = useHoldToTalk({
    voiceReady,
    supported,
    busy,
    recording,
    stopSpeaking,
    startRecording,
    stopRecording,
    processTurn,
    enabled: voiceEnabled,
    onInterrupt: () => setAssignmentPlaying(false),
    onTurnError: (msg) => toast.error(msg),
  })

  const handleNavigate = useCallback(() => {
    const corridorId = topAction?.corridor_id
    if (corridorId) {
      router.push(`/corridors/${corridorId}`)
      return
    }
    toast.error('No corridor assigned')
  }, [router, topAction?.corridor_id])

  const handleReportIncident = useCallback(() => {
    if (unacked) {
      setSelectedIncident(unacked.id)
      router.push('/incidents')
      toast.info('Incident selected — run triage or use voice on the incidents page')
      return
    }
    router.push('/incidents')
  }, [router, setSelectedIncident, unacked])

  const voiceLabel = recording
    ? 'Recording…'
    : busy
      ? 'Thinking…'
      : isSpeaking
        ? 'Speaking…'
        : 'Hold to speak'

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
              : voiceEnabled
                ? 'Key missing'
                : 'Set PRAHARI_ENABLE_VOICE=true'}
          </p>
          {dataAsOf && (
            <p className="mt-1.5 text-[10px] text-[#9397A0]">
              Data as of {new Date(dataAsOf).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
            </p>
          )}
        </Panel>

        {voiceEnabled && (
          <>
            <div className="shrink-0">
              <SegmentedTabs
                options={VOICE_LANGS.map((l) => ({ id: l.id, label: l.label }))}
                value={language}
                onChange={setLanguage}
              />
            </div>

            <VoiceConfirmBar
              pending={!!pendingCmd}
              prompt={confirmPrompt}
              onConfirm={applyConfirm}
              onCancel={cancelConfirm}
              busy={busy}
            />
          </>
        )}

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
                  disabled={!voiceReady || !voiceEnabled || ttsMut.isPending || busy}
                  onClick={() => ttsMut.mutate()}
                >
                  {ttsMut.isPending ? (
                    <Loader2 className="mr-2 inline h-4 w-4 animate-spin" />
                  ) : isSpeaking ? (
                    <Volume2 className="mr-2 inline h-4 w-4 animate-pulse" />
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
          <p className="mt-2 text-sm text-[#5B616E]">
            {voiceEnabled
              ? 'Hold mic → Praharī voice turn → edit transcript → commands run automatically'
              : 'Voice disabled — enable PRAHARI_ENABLE_VOICE on the server'}
          </p>
        </Panel>

        <div className="grid grid-cols-2 gap-2">
          <PillButton
            className="h-14 flex-col gap-1"
            variant="primary"
            disabled={!topAction?.corridor_id || confirmPrompt !== null}
            onClick={handleNavigate}
          >
            <Navigation className="h-5 w-5" />
            Navigate
          </PillButton>
          <PillButton
            className="h-14 flex-col gap-1"
            variant="secondary"
            disabled={!unacked || ackMut.isPending || confirmPrompt !== null}
            onClick={() => unacked && ackMut.mutate(unacked.id)}
          >
            {ackMut.isPending ? (
              <Loader2 className="h-5 w-5 animate-spin" />
            ) : (
              <CheckCircle className="h-5 w-5" />
            )}
            Ack incident
          </PillButton>
          <PillButton
            className="h-14 flex-col gap-1"
            variant="outline"
            disabled={confirmPrompt !== null}
            onClick={handleReportIncident}
          >
            <AlertTriangle className="h-5 w-5" />
            Report incident
          </PillButton>
          {voiceEnabled ? (
            <PillButton
              className="h-14 flex-col gap-1"
              variant="dark"
              disabled={!voiceReady || !supported || busy}
              onPointerDown={onPointerDown}
              onPointerUp={onPointerUp}
              onPointerLeave={onPointerLeave}
              onPointerCancel={onPointerCancel}
            >
              {recording ? (
                <Mic className="h-5 w-5 scale-110" />
              ) : busy ? (
                <Loader2 className="h-5 w-5 animate-spin" />
              ) : isSpeaking ? (
                <Volume2 className="h-5 w-5 animate-pulse" />
              ) : (
                <Mic className="h-5 w-5" />
              )}
              {voiceLabel}
            </PillButton>
          ) : (
            <PillButton className="h-14 flex-col gap-1" variant="dark" disabled>
              <Mic className="h-5 w-5 opacity-50" />
              Voice off
            </PillButton>
          )}
        </div>

        <Panel title="Voice transcript" meta={<span className="text-[10px] text-[#9397A0]">editable</span>} bodyClassName="space-y-2 px-3 py-3">
          <textarea
            value={editedTranscript}
            onChange={(e) => setEditedTranscript(e.target.value)}
            rows={4}
            placeholder={
              voiceReady && voiceEnabled
                ? 'Hold the mic and speak in Kannada, Hindi, or English…'
                : 'Voice offline — type your report here'
            }
            className="w-full resize-y rounded-xl border border-[#EEF0F3] bg-[#F9FAFB] p-3 text-sm text-[#0A0B0D] focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]"
          />
          {speakText && (
            <div className="rounded-xl border border-[#EBF1FF] bg-[#EBF1FF]/40 px-3 py-2">
              <p className="text-[10px] font-medium uppercase tracking-wide text-[#0052FF]">Praharī</p>
              <p className="text-sm text-[#5B616E]">{speakText}</p>
            </div>
          )}
          <p className="text-[11px] text-[#9397A0]">
            {confirmPrompt
              ? 'Confirm pending — tap Confirm or say “confirm” before other actions'
              : 'Edit for your records — commands already ran on voice turn'}
          </p>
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
