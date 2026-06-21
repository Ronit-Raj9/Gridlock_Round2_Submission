import { NextRequest } from 'next/server'
import { BACKEND_URL } from '@/lib/env'

export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'

export async function GET(req: NextRequest) {
  const url = `${BACKEND_URL}/stream/alerts${req.nextUrl.search}`
  try {
    const res = await fetch(url, {
      headers: { Accept: 'text/event-stream' },
      // @ts-expect-error Node fetch duplex for streaming
      duplex: 'half',
    })
    if (!res.ok || !res.body) {
      return new Response(`event: error\ndata: {"message":"backend ${res.status}"}\n\n`, {
        status: 502,
        headers: { 'Content-Type': 'text/event-stream' },
      })
    }
    return new Response(res.body, {
      status: 200,
      headers: {
        'Content-Type': 'text/event-stream',
        'Cache-Control': 'no-cache, no-transform',
        Connection: 'keep-alive',
      },
    })
  } catch {
    return new Response(`event: error\ndata: {"message":"backend unreachable"}\n\n`, {
      status: 503,
      headers: { 'Content-Type': 'text/event-stream' },
    })
  }
}