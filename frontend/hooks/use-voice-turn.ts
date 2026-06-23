'use client'

import { useCallback, useRef, useState } from 'react'
import type { AppRouterInstance } from 'next/dist/shared/lib/app-router-context.shared-runtime'
import { usePathname } from 'next/navigation'

import { api } from '@/lib/api/client'
import { buildVoiceSnapshot } from '@/hooks/use-voice-context'
import {
  commandsNeedCorridors,
  executeVoiceCommands,
  isConfirmUtterance,
  toConfirmedCommand,
} from '@/lib/voice-executor'
import { playVoiceTurnAudio, stopVoicePlayback } from '@/lib/voice-playback'
import type { Corridor } from '@/types/api'
import type { VoiceCommand } from '@/types/voice'

export type UseVoiceTurnOpts = {
  sessionKey: string
  confirmMode: 'full' | 'none'
  router: AppRouterInstance
  corridors?: Corridor[]
  language?: string
}

function readSessionId(key: string): string | undefined {
  if (typeof sessionStorage === 'undefined') return undefined
  return sessionStorage.getItem(key) ?? undefined
}

function writeSessionId(key: string, id: string) {
  if (typeof sessionStorage === 'undefined') return
  sessionStorage.setItem(key, id)
}

export function useVoiceTurn({
  sessionKey,
  confirmMode,
  router,
  corridors: corridorsProp,
  language = 'en-IN',
}: UseVoiceTurnOpts) {
  const pathname = usePathname()
  const [busy, setBusy] = useState(false)
  const [speaking, setSpeaking] = useState(false)
  const [transcript, setTranscript] = useState('')
  const [speakText, setSpeakText] = useState('')
  const [dataAsOf, setDataAsOf] = useState<string | null>(null)
  const [confirmPrompt, setConfirmPrompt] = useState<string | null>(null)
  const [pendingCmd, setPendingCmd] = useState<VoiceCommand | null>(null)
  const pendingCmdRef = useRef<VoiceCommand | null>(null)
  const busyRef = useRef(false)
  const speakingRef = useRef(false)

  pendingCmdRef.current = pendingCmd

  const clearConfirm = useCallback(() => {
    setPendingCmd(null)
    setConfirmPrompt(null)
  }, [])

  const runCommands = useCallback(
    async (commands: VoiceCommand[]) => {
      let corridors = corridorsProp
      if (!corridors && commandsNeedCorridors(commands)) {
        corridors = await api.corridors().catch(() => [])
      }
      return executeVoiceCommands(commands, { router, corridors })
    },
    [corridorsProp, router],
  )

  const stopSpeaking = useCallback(() => {
    stopVoicePlayback()
    speakingRef.current = false
    setSpeaking(false)
  }, [])

  const runPlayback = useCallback(
    async (
      audioB64: string | undefined,
      audioMime: string | undefined,
      text: string,
    ) => {
      const trimmed = text.trim()
      if (!trimmed && !audioB64) return

      if (trimmed) setSpeakText(trimmed)
      busyRef.current = false
      setBusy(false)
      speakingRef.current = true
      setSpeaking(true)

      try {
        await playVoiceTurnAudio(audioB64, audioMime, async () => {
          if (!trimmed) return null
          return api.voiceTts({ text: trimmed, language })
        })
      } finally {
        speakingRef.current = false
        setSpeaking(false)
      }
    },
    [language],
  )

  const speakResponse = useCallback(
    async (text: string) => {
      if (speakingRef.current) stopSpeaking()
      await runPlayback(undefined, undefined, text)
    },
    [runPlayback, stopSpeaking],
  )

  const applyConfirm = useCallback(async () => {
    const cmd = pendingCmdRef.current
    if (busyRef.current || !cmd) return

    setBusy(true)
    busyRef.current = true

    try {
      const exec = await runCommands([toConfirmedCommand(cmd)])

      if (exec.errors.length > 0) {
        const msg = exec.errors.join('. ')
        await runPlayback(undefined, undefined, msg)
        return
      }

      let confirmSpeak = ''
      const sessionId = readSessionId(sessionKey)
      if (sessionId && confirmMode === 'full') {
        const confirmRes = await api.voiceConfirm(sessionId, 'confirm')
        confirmSpeak = confirmRes.speak_text?.trim() ?? ''
      }

      if (confirmMode === 'full') {
        if (!exec.needsUiConfirm) {
          clearConfirm()
        } else {
          setPendingCmd(exec.pending ?? null)
          setConfirmPrompt(exec.prompt ?? 'Confirm to proceed')
        }
      }

      if (confirmSpeak) {
        await runPlayback(undefined, undefined, confirmSpeak)
      }
    } finally {
      if (busyRef.current) {
        busyRef.current = false
        setBusy(false)
      }
    }
  }, [clearConfirm, confirmMode, runCommands, runPlayback, sessionKey])

  const cancelConfirm = useCallback(async () => {
    const sessionId = readSessionId(sessionKey)
    if (sessionId && confirmMode === 'full') {
      await api.voiceConfirm(sessionId, 'cancel')
    }
    clearConfirm()
  }, [clearConfirm, confirmMode, sessionKey])

  const processTurn = useCallback(
    async (capture: { audioB64: string; mimeType: string }) => {
      if (busyRef.current) return
      if (speakingRef.current) stopSpeaking()

      setBusy(true)
      busyRef.current = true

      let playback: { audioB64?: string; audioMime?: string; text: string } | null = null

      try {
        const res = await api.voiceTurn({
          audio_b64: capture.audioB64,
          language,
          mime_type: capture.mimeType,
          ui_snapshot: buildVoiceSnapshot({ pathname }),
          session_id: readSessionId(sessionKey),
          include_audio: true,
        })

        writeSessionId(sessionKey, res.session_id)
        setTranscript(res.transcript)
        setSpeakText(res.speak_text)
        setDataAsOf(res.data_as_of ?? null)

        let exec = await runCommands(res.commands)

        const hadPending = pendingCmdRef.current
        const confirmUtterance =
          confirmMode === 'full' &&
          hadPending &&
          isConfirmUtterance(res.transcript) &&
          !exec.needsUiConfirm &&
          exec.executed.length === 0 &&
          res.commands.length === 0

        let confirmSpeak = ''
        if (confirmUtterance) {
          exec = await runCommands([toConfirmedCommand(hadPending)])
          if (exec.errors.length === 0) {
            const confirmRes = await api.voiceConfirm(res.session_id, 'confirm')
            confirmSpeak = confirmRes.speak_text?.trim() ?? ''
          }
        }

        const failedConfirmUtterance = confirmUtterance && exec.errors.length > 0

        if (confirmMode === 'full') {
          if (exec.needsUiConfirm) {
            setPendingCmd(exec.pending ?? null)
            setConfirmPrompt(exec.prompt ?? res.needs_confirm?.prompt ?? res.confirm_prompt ?? 'Confirm to proceed')
          } else if (failedConfirmUtterance) {
            /* keep pending for retry */
          } else if (res.needs_confirm && !exec.executed.length) {
            setConfirmPrompt(res.needs_confirm.prompt ?? res.confirm_prompt ?? 'Confirm to proceed')
          } else {
            clearConfirm()
          }
        }

        if (failedConfirmUtterance) {
          playback = { text: exec.errors.join('. ') }
        } else if (confirmSpeak) {
          playback = { text: confirmSpeak }
        } else {
          playback = {
            audioB64: res.audio_b64,
            audioMime: res.audio_mime,
            text: res.speak_text,
          }
        }
      } finally {
        if (busyRef.current) {
          busyRef.current = false
          setBusy(false)
        }
      }

      if (playback) {
        await runPlayback(playback.audioB64, playback.audioMime, playback.text)
      }
    },
    [clearConfirm, confirmMode, language, pathname, runCommands, runPlayback, sessionKey, stopSpeaking],
  )

  return {
    processTurn,
    speakResponse,
    busy,
    speaking,
    stopSpeaking,
    transcript,
    speakText,
    confirmPrompt: confirmMode === 'full' ? confirmPrompt : null,
    pendingCmd: confirmMode === 'full' ? pendingCmd : null,
    applyConfirm,
    cancelConfirm,
    dataAsOf,
  }
}
