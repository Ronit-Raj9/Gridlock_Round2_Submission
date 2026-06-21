export type SseEvent = { event: string; data: string }

/** Parse one or more complete SSE frames from a buffer (handles CRLF from sse-starlette). */
export function parseSseBuffer(buffer: string): { events: SseEvent[]; remainder: string } {
  const normalized = buffer.replace(/\r\n/g, '\n')
  const chunks = normalized.split('\n\n')
  const remainder = chunks.pop() ?? ''
  const events: SseEvent[] = []

  for (const chunk of chunks) {
    // Do NOT trim the chunk — trailing spaces on `data:` lines are word separators.
    if (!chunk) continue

    let event = 'message'
    const dataLines: string[] = []

    for (const line of chunk.split('\n')) {
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) {
        // SSE spec: optional single space after `data:`; preserve the rest verbatim.
        const raw = line.slice(5)
        dataLines.push(raw.startsWith(' ') ? raw.slice(1) : raw)
      }
    }

    const data = dataLines.join('\n')
    if (data) events.push({ event, data })
  }

  return { events, remainder }
}

/** Consume a fetch ReadableStream of SSE frames. */
export async function consumeSse(
  body: ReadableStream<Uint8Array>,
  onEvent: (ev: SseEvent) => void,
): Promise<void> {
  const reader = body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    const { events, remainder } = parseSseBuffer(buffer)
    buffer = remainder
    for (const ev of events) onEvent(ev)
  }

  if (buffer.trim()) {
    const { events } = parseSseBuffer(`${buffer}\n\n`)
    for (const ev of events) onEvent(ev)
  }
}