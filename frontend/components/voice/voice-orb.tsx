'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { usePathname, useRouter } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Check, ChevronDown, ChevronUp, Loader2, Mic, MicOff, Volume2 } from 'lucide-react'
import { api } from '@/lib/api/client'
import { useVoiceInput } from '@/hooks/use-voice-input'
import { getUiSnapshot } from '@/hooks/use-voice-context'
import { executeVoiceCommands } from '@/lib/voice-executor'
import { playVoiceB64, stopVoicePlayback } from '@/lib/voice-playback'
import { cn } from '@/lib/utils'


const SESSION_KEY = 'prahari-voice-session-id'

const VOICE_LANGS = [
  { id: 'en-IN' as const, label: 'EN' },
  { id: 'kn-IN' as const, label: 'ಕನ್' },
  { id: 'hi-IN' as const, label: 'हि' },
]

type OrbState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'confirm'

function readSessionId(): string | undefined {
  if (typeof sessionStorage === 'undefined') return undefined
  return sessionStorage.getItem(SESSION_KEY) ?? undefined
}

function writeSessionId(id: string) {
  if (typeof sessionStorage === 'undefined') return
  sessionStorage.setItem(SESSION_KEY, id)
}

export function VoiceOrb() {
  const router = useRouter()
  const pathname = usePathname()
  const [language, setLanguage] = useState('en-IN')
  const [orbState, setOrbState] = useState<OrbState>('idle')
  const [panelOpen, setPanelOpen] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [speakText, setSpeakText] = useState('')
  const [lastError, setLastError] = useState<string | null>(null)
  const [confirmPrompt, setConfirmPrompt] = useState<string | null>(null)
  const busyRef = useRef(false)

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

  useEffect(() => () => {
    cleanup()
    stopVoicePlayback()
  }, [cleanup])

  const speakResponse = useCallback(
    async (text: string) => {
      if (!text.trim()) return
      setOrbState('speaking')
      try {
        const tts = await api.voiceTts({ text: text.trim(), language })
        await playVoiceB64(tts.audio_b64, tts.audio_mime)
      } catch {
        toast.error('Voice playback failed')
      }
    },
    [language],
  )

  const processTurn = useCallback(
    async (capture: { audioB64: string; mimeType: string }) => {
      if (busyRef.current) return
      busyRef.current = true
      setOrbState('thinking')
      setLastError(null)

      try {
        const res = await api.voiceTurn({
          audio_b64: capture.audioB64,
          language,
          mime_type: capture.mimeType,
          ui_snapshot: getUiSnapshot(pathname),
          session_id: readSessionId(),
        })

        writeSessionId(res.session_id)
        setTranscript(res.transcript)
        setSpeakText(res.speak_text)
        setPanelOpen(true)

        const corridors = await api.corridors().catch(() => [])
        const exec = await executeVoiceCommands(res.commands, { router, corridors })

        if (exec.needsUiConfirm) {
          setConfirmPrompt(exec.prompt ?? res.needs_confirm?.prompt ?? 'Say confirm to proceed')
          setOrbState('confirm')
        } else if (res.needs_confirm) {
          setConfirmPrompt(res.needs_confirm.prompt ?? 'Say confirm to proceed')
          setOrbState('confirm')
        }

        if (res.sources?.length) {
          toast.message('Grounded', {
            description: res.sources
              .map((s) => {
                const kind = (s as { kind?: string }).kind
                return kind ?? Object.keys(s)[0] ?? 'source'
              })
              .slice(0, 4)
              .join(' · '),
          })
        }

        await speakResponse(res.speak_text)

        if (!res.needs_confirm) {
          setOrbState('idle')
          setConfirmPrompt(null)
        }
      } catch (err) {
        const msg = err instanceof Error ? err.message : 'Voice turn failed'
        setLastError(msg)
        setPanelOpen(true)
        setOrbState(confirmPrompt ? 'confirm' : 'idle')
        toast.error(msg, { duration: 5000 })
      } finally {
        busyRef.current = false
      }
    },
    [confirmPrompt, language, pathname, router, speakResponse],
  )

  const handlePointerDown = useCallback(async () => {
    if (!voiceReady || !supported || busyRef.current) return
    stopVoicePlayback()
    setOrbState('listening')
    await startRecording()
  }, [voiceReady, supported, startRecording])

  const handlePointerUp = useCallback(async () => {
    if (!recording) return
    const capture = await stopRecording()
    if (capture) await processTurn(capture)
    else if (orbState === 'listening') setOrbState(confirmPrompt ? 'confirm' : 'idle')
  }, [recording, stopRecording, processTurn, orbState, confirmPrompt])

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
                disabled={!voiceReady || orbState === 'thinking' || orbState === 'speaking'}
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
            {confirmPrompt && (
              <div className="flex items-start gap-2 rounded-xl border border-[#ED702F]/30 bg-[#ED702F]/10 px-2.5 py-2">
                <Check className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#ED702F]" />
                <p className="text-[11px] leading-snug text-[#5B616E]">{confirmPrompt}</p>
              </div>
            )}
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
            {!transcript && !speakText && !lastError && (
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
          {/* State ring */}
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
            disabled={!voiceReady || !supported || orbState === 'thinking' || orbState === 'speaking'}
            onPointerDown={handlePointerDown}
            onPointerUp={handlePointerUp}
            onPointerLeave={handlePointerUp}
            onPointerCancel={handlePointerUp}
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
            ) : orbState === 'thinking' ? (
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