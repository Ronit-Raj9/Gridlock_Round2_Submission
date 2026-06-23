/** Decode base64 WAV/MP3 from Sarvam TTS and play in-browser. */

let currentAudio: HTMLAudioElement | null = null
let currentUrl: string | null = null
let playbackAbort: AbortController | null = null

function detachAudio() {
  if (currentAudio) {
    currentAudio.onended = null
    currentAudio.onerror = null
    currentAudio.pause()
    try {
      currentAudio.currentTime = 0
    } catch {
      /* ignore */
    }
    currentAudio.removeAttribute('src')
    currentAudio.load()
    currentAudio = null
  }
  if (currentUrl) {
    URL.revokeObjectURL(currentUrl)
    currentUrl = null
  }
}

export function stopVoicePlayback() {
  playbackAbort?.abort()
  playbackAbort = null
  detachAudio()
}

function beginPlayback(): AbortSignal {
  stopVoicePlayback()
  playbackAbort = new AbortController()
  return playbackAbort.signal
}

export async function playVoiceB64(
  audioB64: string,
  mime = 'audio/wav',
  signal?: AbortSignal,
): Promise<boolean> {
  const sig = signal ?? beginPlayback()
  if (sig.aborted) return false

  detachAudio()

  const bytes = Uint8Array.from(atob(audioB64), (c) => c.charCodeAt(0))
  const blob = new Blob([bytes], { type: mime })
  const url = URL.createObjectURL(blob)
  currentUrl = url
  const audio = new Audio(url)
  currentAudio = audio

  return new Promise<boolean>((resolve) => {
    const finish = (played: boolean) => {
      sig.removeEventListener('abort', onAbort)
      if (currentAudio === audio) detachAudio()
      if (playbackAbort?.signal === sig) playbackAbort = null
      resolve(played)
    }

    const onAbort = () => finish(false)

    sig.addEventListener('abort', onAbort)
    if (sig.aborted) {
      onAbort()
      return
    }

    audio.onended = () => finish(true)
    audio.onerror = () => finish(false)
    void audio.play().catch(() => finish(false))
  })
}

type TtsFallback = () => Promise<{ audio_b64: string; audio_mime?: string } | null | undefined>

/** Play inline audio from a voice turn response; returns true when playback ran. */
export async function playVoiceTurnAudio(
  audioB64: string | undefined,
  audioMime?: string,
  ttsFallback?: TtsFallback,
  signal?: AbortSignal,
): Promise<boolean> {
  const sig = signal ?? beginPlayback()
  if (sig.aborted) return false

  if (audioB64) {
    try {
      const played = await playVoiceB64(audioB64, audioMime ?? 'audio/wav', sig)
      if (played) return true
    } catch {
      /* inline decode/play failed — fall through to TTS */
    }
  }

  if (sig.aborted) return false

  if (ttsFallback) {
    try {
      const tts = await ttsFallback()
      if (sig.aborted) return false
      if (tts?.audio_b64) {
        return playVoiceB64(tts.audio_b64, tts.audio_mime ?? 'audio/wav', sig)
      }
    } catch {
      /* TTS fallback failed */
    }
  }

  return false
}
