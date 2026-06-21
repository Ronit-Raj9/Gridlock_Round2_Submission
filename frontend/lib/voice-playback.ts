/** Decode base64 WAV/MP3 from Sarvam TTS and play in-browser. */

let currentAudio: HTMLAudioElement | null = null

export function stopVoicePlayback() {
  if (currentAudio) {
    currentAudio.pause()
    currentAudio = null
  }
}

export async function playVoiceB64(audioB64: string, mime = 'audio/wav'): Promise<void> {
  stopVoicePlayback()
  const bytes = Uint8Array.from(atob(audioB64), (c) => c.charCodeAt(0))
  const blob = new Blob([bytes], { type: mime })
  const url = URL.createObjectURL(blob)
  const audio = new Audio(url)
  currentAudio = audio
  await new Promise<void>((resolve, reject) => {
    audio.onended = () => {
      URL.revokeObjectURL(url)
      resolve()
    }
    audio.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('Audio playback failed'))
    }
    void audio.play().catch(reject)
  })
}