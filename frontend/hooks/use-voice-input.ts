'use client'

import { useCallback, useRef, useState } from 'react'

export type VoiceCapture = {
  audioB64: string
  mimeType: string
  durationMs: number
}

type UseVoiceInputOptions = {
  maxDurationMs?: number
  onError?: (message: string) => void
}

function pickMimeType(): string {
  if (typeof MediaRecorder === 'undefined') return 'audio/webm'
  const candidates = [
    'audio/webm;codecs=opus',
    'audio/webm',
    'audio/ogg;codecs=opus',
    'audio/mp4',
  ]
  for (const t of candidates) {
    if (MediaRecorder.isTypeSupported(t)) return t
  }
  return 'audio/webm'
}

function blobToBase64(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onloadend = () => {
      const data = reader.result as string
      const b64 = data.includes(',') ? data.split(',')[1] : data
      resolve(b64)
    }
    reader.onerror = () => reject(reader.error)
    reader.readAsDataURL(blob)
  })
}

export function useVoiceInput(opts: UseVoiceInputOptions = {}) {
  const { maxDurationMs = 30_000, onError } = opts
  const [recording, setRecording] = useState(false)
  const [supported, setSupported] = useState(true)

  const recorderRef = useRef<MediaRecorder | null>(null)
  const chunksRef = useRef<Blob[]>([])
  const streamRef = useRef<MediaStream | null>(null)
  const startedAtRef = useRef(0)
  const maxTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null)

  const cleanup = useCallback(() => {
    if (maxTimerRef.current) clearTimeout(maxTimerRef.current)
    streamRef.current?.getTracks().forEach((t) => t.stop())
    streamRef.current = null
    recorderRef.current = null
    chunksRef.current = []
    setRecording(false)
  }, [])

  const stopRecording = useCallback(async (): Promise<VoiceCapture | null> => {
    const rec = recorderRef.current
    if (!rec || rec.state === 'inactive') {
      cleanup()
      return null
    }

    return new Promise((resolve) => {
      rec.onstop = async () => {
        const mime = rec.mimeType || pickMimeType()
        const blob = new Blob(chunksRef.current, { type: mime })
        const durationMs = Date.now() - startedAtRef.current
        cleanup()
        if (blob.size < 1024 || durationMs < 400) {
          onError?.('Recording too short — hold the mic for at least one second')
          resolve(null)
          return
        }
        try {
          const audioB64 = await blobToBase64(blob)
          resolve({ audioB64, mimeType: mime, durationMs })
        } catch {
          onError?.('Could not encode audio')
          resolve(null)
        }
      }
      rec.stop()
    })
  }, [cleanup, onError])

  const startRecording = useCallback(async () => {
    if (typeof navigator === 'undefined' || !navigator.mediaDevices?.getUserMedia) {
      setSupported(false)
      onError?.('Microphone not available in this browser')
      return false
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({
        audio: {
          echoCancellation: true,
          noiseSuppression: true,
          channelCount: 1,
          sampleRate: 16_000,
        },
      })
      const mime = pickMimeType()
      const rec = new MediaRecorder(stream, { mimeType: mime })
      chunksRef.current = []
      rec.ondataavailable = (e) => {
        if (e.data.size > 0) chunksRef.current.push(e.data)
      }
      rec.start(250)
      recorderRef.current = rec
      streamRef.current = stream
      startedAtRef.current = Date.now()
      setRecording(true)

      maxTimerRef.current = setTimeout(() => {
        void stopRecording()
      }, maxDurationMs)
      return true
    } catch {
      setSupported(false)
      onError?.('Microphone permission denied')
      return false
    }
  }, [maxDurationMs, onError, stopRecording])

  return {
    recording,
    supported,
    startRecording,
    stopRecording,
    cleanup,
  }
}