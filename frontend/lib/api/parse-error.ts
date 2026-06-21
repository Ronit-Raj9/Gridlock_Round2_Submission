/** Turn FastAPI / proxy error bodies into short user-facing strings. */

export function parseApiErrorMessage(raw: string, fallback = 'Request failed'): string {
  if (!raw?.trim()) return fallback
  const text = raw.trim()

  try {
    const json = JSON.parse(text) as { detail?: unknown; error?: { message?: string } }
    if (typeof json.detail === 'string') return shortenVoiceError(json.detail)
    if (Array.isArray(json.detail)) {
      const msgs = json.detail
        .map((d) => (typeof d === 'object' && d && 'msg' in d ? String((d as { msg: string }).msg) : ''))
        .filter(Boolean)
      if (msgs.length) return msgs.join(' · ')
    }
    if (json.error?.message) return shortenVoiceError(json.error.message)
  } catch {
    /* not JSON */
  }

  return shortenVoiceError(text)
}

function shortenVoiceError(msg: string): string {
  const m = msg.trim()
  if (!m) return 'Request failed'

  // Strip httpx noise from backend wrappers.
  if (m.includes('Failed to read the file')) {
    return 'Microphone audio was not readable — hold the mic and speak clearly'
  }
  if (m.includes('No speech detected')) return m
  if (m.includes('Audio too short') || m.includes('hold the mic')) return m
  if (m.includes('Voice turn error:')) {
    const inner = m.replace(/^Voice turn error:\s*/i, '')
    if (inner.includes('Failed to read the file')) {
      return 'Microphone audio was not readable — hold the mic and speak clearly'
    }
    if (inner.includes('No speech detected')) return inner
    if (inner.includes('Sarvam')) return inner.split('\n')[0].slice(0, 180)
  }
  if (m.includes('Sarvam STT error')) return m.split('\n')[0].slice(0, 180)
  if (m.includes('Sarvam TTS error')) return m.split('\n')[0].slice(0, 180)

  return m.length > 200 ? `${m.slice(0, 197)}…` : m
}