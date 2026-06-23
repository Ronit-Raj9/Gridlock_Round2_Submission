'use client'

import { useCallback } from 'react'

import type { VoiceCapture } from '@/hooks/use-voice-input'
import { stopVoicePlayback } from '@/lib/voice-playback'

export type UseHoldToTalkOpts = {
  voiceReady: boolean
  supported: boolean
  busy: boolean
  recording: boolean
  stopSpeaking: () => void
  startRecording: () => Promise<boolean>
  stopRecording: () => Promise<VoiceCapture | null>
  processTurn: (capture: VoiceCapture) => Promise<void>
  enabled?: boolean
  onInterrupt?: () => void
  onTurnStart?: () => void
  onTurnError?: (message: string) => void
}

export function useHoldToTalk({
  voiceReady,
  supported,
  busy,
  recording,
  stopSpeaking,
  startRecording,
  stopRecording,
  processTurn,
  enabled = true,
  onInterrupt,
  onTurnStart,
  onTurnError,
}: UseHoldToTalkOpts) {
  const onPointerDown = useCallback(async () => {
    if (!enabled || !voiceReady || !supported || busy) return
    stopSpeaking()
    stopVoicePlayback()
    onInterrupt?.()
    await startRecording()
  }, [enabled, voiceReady, supported, busy, stopSpeaking, onInterrupt, startRecording])

  const onPointerUp = useCallback(async () => {
    if (!recording) return
    const capture = await stopRecording()
    if (!capture) return
    onTurnStart?.()
    try {
      await processTurn(capture)
    } catch (err) {
      const msg = err instanceof Error ? err.message : 'Voice turn failed'
      onTurnError?.(msg)
    }
  }, [recording, stopRecording, processTurn, onTurnStart, onTurnError])

  return {
    onPointerDown,
    onPointerUp,
    onPointerLeave: onPointerUp,
    onPointerCancel: onPointerUp,
    recording,
  }
}
