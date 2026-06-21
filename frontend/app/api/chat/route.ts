import { NextRequest, NextResponse } from 'next/server'
import { ALLOW_FIXTURES, BACKEND_URL } from '@/lib/env'
import * as fixtures from '@/lib/api/fixtures'

export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'

async function streamFixture(prompt: string) {
  const reply = fixtures.getChatReply(prompt)
  const encoder = new TextEncoder()

  const stream = new ReadableStream({
    async start(controller) {
      const meta = JSON.stringify({
        mode: reply.mode,
        tool_runs: reply.tool_runs,
        sources: reply.sources,
      })
      controller.enqueue(encoder.encode(`event: meta\ndata: ${meta}\n\n`))
      const chunks = reply.text.split(/(?<=[.!?])\s+|\n{2,}/).filter((c) => c.trim())
      const pieces = chunks.length > 0 ? chunks : [reply.text]
      for (const chunk of pieces) {
        const piece = chunk.endsWith(' ') ? chunk : `${chunk} `
        controller.enqueue(encoder.encode(`event: token\ndata: ${piece}\n\n`))
        await new Promise((r) => setTimeout(r, 20))
      }
      controller.enqueue(encoder.encode('event: done\ndata: {}\n\n'))
      controller.close()
    },
  })

  return new Response(stream, {
    headers: {
      'Content-Type': 'text/event-stream',
      'Cache-Control': 'no-cache, no-transform',
      Connection: 'keep-alive',
    },
  })
}

export async function POST(req: NextRequest) {
  const body = await req.json()
  const messages = body.messages ?? []
  const prompt = messages.at(-1)?.content ?? ''

  const payload = {
    messages: body.messages ?? [],
    date: body.date,
    shift: body.shift,
    ui_snapshot: body.ui_snapshot,
    stream: true,
  }

  try {
    const res = await fetch(`${BACKEND_URL}/chat`, {
      method: 'POST',
      headers: {
        'Content-Type': 'application/json',
        Accept: 'text/event-stream',
      },
      body: JSON.stringify(payload),
    })

    if (res.ok && res.body) {
      return new Response(res.body, {
        status: 200,
        headers: {
          'Content-Type': 'text/event-stream',
          'Cache-Control': 'no-cache, no-transform',
          Connection: 'keep-alive',
        },
      })
    }
  } catch {
    /* fall through */
  }

  if (!ALLOW_FIXTURES) {
    return NextResponse.json(
      { error: 'backend_unreachable', detail: 'Copilot requires the FastAPI backend.' },
      { status: 503 },
    )
  }
  return streamFixture(prompt)
}