import assert from 'node:assert/strict'

function parseSseBuffer(buffer) {
  const normalized = buffer.replace(/\r\n/g, '\n')
  const chunks = normalized.split('\n\n')
  const remainder = chunks.pop() ?? ''
  const events = []
  for (const chunk of chunks) {
    if (!chunk) continue
    let event = 'message'
    const dataLines = []
    for (const line of chunk.split('\n')) {
      if (!line || line.startsWith(':')) continue
      if (line.startsWith('event:')) event = line.slice(6).trim()
      else if (line.startsWith('data:')) {
        const raw = line.slice(5)
        dataLines.push(raw.startsWith(' ') ? raw.slice(1) : raw)
      }
    }
    const data = dataLines.join('\n')
    if (data) events.push({ event, data })
  }
  return { events, remainder }
}

const frame = 'event: token\r\ndata: If \r\n\r\nevent: token\r\ndata: KR \r\n\r\n'
const { events } = parseSseBuffer(frame)
assert.equal(events.length, 2)
assert.equal(events[0].data, 'If ')
assert.equal(events[1].data, 'KR ')
assert.equal(events.map((e) => e.data).join(''), 'If KR ')
console.log('sse-client spacing test ok')