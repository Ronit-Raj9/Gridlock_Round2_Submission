'use client'

import { useCallback, useEffect, useState } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ChevronDown, ChevronUp, Loader2, Mic, MicOff, Volume2 } from 'lucide-react'
import { api } from '@/lib/api/client'
import { useVoiceInput } from '@/hooks/use-voice-input'
import { useHoldToTalk } from '@/hooks/use-hold-to-talk'
import { useVoiceTurn } from '@/hooks/use-voice-turn'
import { stopVoicePlayback } from '@/lib/voice-playback'
import { VoiceConfirmBar } from '@/components/voice/voice-confirm-bar'
import { cn } from '@/lib/utils'

const SESSION_KEY = 'prahari-voice-session-id'

const VOICE_LANGS = [
  { id: 'en-IN' as const, label: 'EN' },
  { id: 'kn-IN' as const, label: 'ಕನ್' },
  { id: 'hi-IN' as const, label: 'हि' },
]

type OrbState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'confirm'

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

export function VoiceOrb() {
  const router = useRouter()
  const pathname = usePathname()
  const [language, setLanguage] = useState('en-IN')
  const [panelOpen, setPanelOpen] = useState(false)
  const [lastError, setLastError] = useState<string | null>(null)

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

  const { data: voiceStatus, isLoading: statusLoading } = useQuery({
    queryKey: ['voice-status'],
    queryFn: api.voiceStatus,
    staleTime: 60_000,
  })

  const voiceReady = voiceStatus?.ready ?? false
  const voiceEnabled = voiceStatus?.enabled ?? false

  const { recording, supported, startRecording, stopRecording, cleanup } = useVoiceInput({
    onError: (msg) => toast.error(msg),
  })

  const handleTurnStart = useCallback(() => {
    setLastError(null)
    setPanelOpen(true)
  }, [])

  const handleTurnError = useCallback((msg: string) => {
    setLastError(msg)
    toast.error(msg)
  }, [])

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
    onTurnStart: handleTurnStart,
    onTurnError: handleTurnError,
  })

  useEffect(() => () => {
    cleanup()
    stopVoicePlayback()
  }, [cleanup])

  const orbState: OrbState =
    confirmPrompt && !busy && !recording && !speaking
      ? 'confirm'
      : recording
        ? 'listening'
        : busy
          ? 'thinking'
          : speaking
            ? 'speaking'
            : 'idle'

  if (pathname === '/field') return null
  if (statusLoading) return null
  if (!voiceEnabled) return null

  const stateLabel: Record<OrbState, string> = {
    idle: 'Hold to speak',
    listening: 'Listening…',
    thinking: 'Thinking…',
    speaking: 'Speaking…',
    confirm: 'Confirm?',
  }

  return (
    <div
      className="fixed bottom-20 right-4 z-[60] flex flex-col items-end gap-2 md:bottom-6 md:right-6"
      aria-label="Praharī voice assistant"
    >
      {panelOpen && (
        <div className="w-72 rounded-2xl border border-[#EEF0F3] bg-white/95 shadow-lg backdrop-blur-sm">
          <div className="flex items-center justify-between border-b border-[#EEF0F3] px-3 py-2">
            <span className="text-[11px] font-semibold uppercase tracking-wide text-[#9397A0]">
              Voice · {stateLabel[orbState]}
            </span>
            <button
              type="button"
              onClick={() => setPanelOpen(false)}
              className="rounded-md p-1 text-[#9397A0] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]"
              aria-label="Collapse voice panel"
            >
              <ChevronDown className="h-4 w-4" />
            </button>
          </div>

          <div className="flex gap-1 px-3 pt-2">
            {VOICE_LANGS.map((l) => (
              <button
                key={l.id}
                type="button"
                disabled={!voiceReady || busy}
                onClick={() => setLanguage(l.id)}
                className={cn(
                  'rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors',
                  language === l.id
                    ? 'bg-[#EBF1FF] text-[#0052FF]'
                    : 'text-[#5B616E] hover:bg-[#F9FAFB]',
                )}
              >
                {l.label}
              </button>
            ))}
          </div>

          <div className="space-y-2 px-3 py-2.5">
            {lastError && (
              <div className="rounded-xl border border-[#CF202F]/25 bg-[#FFF0F0] px-2.5 py-2">
                <p className="text-[11px] leading-snug text-[#CF202F]">{lastError}</p>
              </div>
            )}
            <VoiceConfirmBar
              pending={!!pendingCmd}
              prompt={confirmPrompt}
              onConfirm={applyConfirm}
              onCancel={cancelConfirm}
              busy={busy}
              size="sm"
            />
            {transcript && (
              <div>
                <p className="mb-0.5 text-[10px] font-medium uppercase tracking-wide text-[#9397A0]">You</p>
                <p className="text-xs leading-relaxed text-[#0A0B0D]">{transcript}</p>
              </div>
            )}
            {speakText && (
              <div>
                <p className="mb-0.5 text-[10px] font-medium uppercase tracking-wide text-[#0052FF]">Praharī</p>
                <p className="text-xs leading-relaxed text-[#5B616E]">{speakText}</p>
              </div>
            )}
            {dataAsOf && (
              <p className="text-[10px] text-[#9397A0]">
                Data as of {new Date(dataAsOf).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })}
              </p>
            )}
            {!transcript && !speakText && !lastError && !confirmPrompt && (
              <p className="text-xs text-[#9397A0]">
                {voiceReady
                  ? 'Hold the mic for 1–2 seconds, then ask e.g. “What’s the situation?” or “Open incidents”.'
                  : 'Voice offline — configure Sarvam API key.'}
              </p>
            )}
          </div>
        </div>
      )}

      <div className="flex items-center gap-2">
        {!panelOpen && (transcript || speakText || confirmPrompt) && (
          <button
            type="button"
            onClick={() => setPanelOpen(true)}
            className="rounded-full border border-[#EEF0F3] bg-white px-3 py-1.5 text-[11px] font-medium text-[#5B616E] shadow-sm hover:border-[#0052FF]/30 hover:text-[#0052FF]"
          >
            {confirmPrompt ? 'Confirm pending' : 'Show transcript'}
          </button>
        )}

        {panelOpen && !transcript && !speakText && (
          <button
            type="button"
            onClick={() => setPanelOpen(false)}
            className="rounded-full border border-[#EEF0F3] bg-white p-2 text-[#9397A0] shadow-sm"
            aria-label="Minimize panel"
          >
            <ChevronUp className="h-4 w-4" />
          </button>
        )}

        <div className="relative">
          <span
            className={cn(
              'pointer-events-none absolute inset-0 rounded-full transition-all duration-300',
              orbState === 'listening' && 'animate-ping bg-[#0052FF]/25',
              orbState === 'thinking' && 'animate-pulse bg-[#0052FF]/20 scale-125',
              orbState === 'speaking' && 'animate-pulse bg-[#098551]/20 scale-110',
              orbState === 'confirm' && 'bg-[#ED702F]/20 scale-110',
            )}
          />

          <button
            type="button"
            disabled={!voiceReady || !supported || busy}
            onPointerDown={onPointerDown}
            onPointerUp={onPointerUp}
            onPointerLeave={onPointerLeave}
            onPointerCancel={onPointerCancel}
            className={cn(
              'relative flex h-14 w-14 items-center justify-center rounded-full shadow-lg transition-all',
              'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(0,82,255,0.45)] focus-visible:ring-offset-2',
              voiceReady
                ? cn(
                    'bg-[#0052FF] text-white hover:bg-[#014CEC] active:scale-95',
                    orbState === 'confirm' && 'ring-2 ring-[#ED702F] ring-offset-2',
                    recording && 'scale-105 shadow-[0_0_0_4px_rgba(0,82,255,0.25)]',
                  )
                : 'cursor-not-allowed bg-[#DCDFE4] text-[#9397A0]',
            )}
            aria-label={voiceReady ? stateLabel[orbState] : 'Voice unavailable'}
            title={voiceReady ? stateLabel[orbState] : 'Voice offline'}
          >
            {!voiceReady ? (
              <MicOff className="h-6 w-6" />
            ) : busy ? (
              <Loader2 className="h-6 w-6 animate-spin" />
            ) : orbState === 'speaking' ? (
              <Volume2 className="h-6 w-6 animate-pulse" />
            ) : (
              <Mic className={cn('h-6 w-6', recording && 'scale-110')} />
            )}
          </button>
        </div>
      </div>
    </div>
  )
}
