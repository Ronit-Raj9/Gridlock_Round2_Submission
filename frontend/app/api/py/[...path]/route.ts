import { NextRequest, NextResponse } from 'next/server'
import { ALLOW_FIXTURES, BACKEND_URL } from '@/lib/env'
import * as fixtures from '@/lib/api/fixtures'
import type { ShiftId } from '@/types/domain'

async function proxy(req: NextRequest, path: string): Promise<NextResponse | null> {
  const url = `${BACKEND_URL}/${path}${req.nextUrl.search}`
  try {
    const init: RequestInit = {
      method: req.method,
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      signal: AbortSignal.timeout(30_000),
    }
    if (req.method !== 'GET' && req.method !== 'HEAD') {
      init.body = await req.text()
    }
    const res = await fetch(url, init)
    const text = await res.text()
    const headers = new Headers({
      'Content-Type': res.headers.get('Content-Type') ?? 'application/json',
      'X-Backend-Connected': 'true',
    })
    return new NextResponse(text, { status: res.status, headers })
  } catch {
    return null
  }
}

async function fixtureResponse(path: string, req: NextRequest): Promise<NextResponse> {
  const sp = req.nextUrl.searchParams
  const date = sp.get('date') ?? fixtures.DEFAULT_CONTEXT.date
  const shift = Number(sp.get('shift') ?? fixtures.DEFAULT_CONTEXT.shift) as ShiftId

  if (path === 'corridors') return NextResponse.json(fixtures.CORRIDORS)
  if (path === 'forecast') return NextResponse.json(fixtures.getForecast(date, shift))
  if (path === 'staffing') return NextResponse.json(fixtures.getStaffing(date, shift))
  if (path === 'briefing') return NextResponse.json(fixtures.getBriefing(date, shift))
  if (path === 'health') return NextResponse.json({ status: 'ok' })
  if (path === 'ready') return NextResponse.json({ ready: true })
  if (path === 'frames') return NextResponse.json(fixtures.getFramesBundle(date))
  if (path === 'model-card') return NextResponse.json(fixtures.getModelCard())
  if (path === 'audit') return NextResponse.json(fixtures.getAudit(Number(sp.get('limit') ?? 50)))

  if (path === 'incidents') {
    return NextResponse.json({
      incidents: fixtures.getIncidents(date, shift),
      source: 'fixtures',
      date,
      shift: shift - 1,
    })
  }

  if (path === 'optimize' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(
      fixtures.getOptimize(body.date ?? date, (body.shift ?? shift) as ShiftId, body.p ?? 18, body.tau ?? 6, body.robust ?? true),
    )
  }

  if (path === 'divert' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getDivert(body.closed_corridor ?? 10))
  }

  if (path === 'inject-event' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getInject(body.date ?? date, (body.shift ?? shift) as ShiftId, body.corridor ?? 4, body.magnitude ?? 3, body.p ?? 18))
  }

  if (path === 'simulate' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getSimulateRes(body.date ?? date, (body.shift ?? shift) as ShiftId, body.placement ?? {}))
  }

  if (path === 'chat' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getChatReply(body.messages?.at(-1)?.content ?? ''))
  }

  if (path === 'deployments' && req.method === 'POST') {
    return NextResponse.json({ id: `dep-${Date.now()}`, status: 'published' })
  }

  if (path.startsWith('incidents/') && path.endsWith('/ack') && req.method === 'POST') {
    return NextResponse.json({ ok: true })
  }

  if (path === 'actions') {
    const p = Number(sp.get('p') ?? 8)
    return NextResponse.json(fixtures.getActionsResponse(date, shift, p))
  }

  if (path.startsWith('actions/') && req.method === 'POST') {
    return NextResponse.json({ ok: true })
  }

  if (path === 'close-corridor' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(
      fixtures.getCloseCorridor(
        body.date ?? date,
        (body.shift ?? shift) as ShiftId,
        body.closed_corridor ?? 10,
        body.p ?? 8,
        body.tau ?? 6,
        body.robust ?? true,
      ),
    )
  }

  if (path === 'shift-plan') {
    return NextResponse.json(fixtures.getShiftPlan(date))
  }

  if (path === 'hotspots') {
    const k = Number(sp.get('k') ?? 10)
    return NextResponse.json(fixtures.getHotspots(date, shift, k))
  }

  if (path === 'anomalies') {
    return NextResponse.json(fixtures.getAnomalies(date, shift))
  }

  if (path === 'validation') {
    return NextResponse.json({
      ...fixtures.getValidation(),
      ...fixtures.getValidationFixture(),
    })
  }

  if (path === 'surge') {
    return NextResponse.json(fixtures.getSurge(date, shift))
  }

  if (path === 'alert-settings') {
    if (req.method === 'PUT') {
      const body = await req.json()
      const uiBody = {
        thresholds: {
          watch_ratio: body.thresholds?.watch ?? body.thresholds?.watch_ratio ?? 1.5,
          warning_ratio: body.thresholds?.warning ?? body.thresholds?.warning_ratio ?? 3,
          critical_ratio: body.thresholds?.critical ?? body.thresholds?.critical_ratio ?? 6,
        },
        ack_fatigue_min: body.ack_fatigue_minutes ?? body.ack_fatigue_min ?? 15,
        channels: body.channels ?? ['sse', 'toast', 'whatsapp'],
      }
      return NextResponse.json(fixtures.putAlertSettings(uiBody))
    }
    return NextResponse.json(fixtures.getAlertSettings())
  }

  if (path === 'draft-order' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getDraftOrder(body))
  }

  if (path === 'green-corridor/plan' && req.method === 'POST') {
    const body = await req.json()
    if (body.origin_corridor != null) {
      return NextResponse.json(fixtures.getGreenCorridorPlan(body))
    }
    const originId = fixtures.CORRIDORS.find((c) => c.name === body.origin)?.id ?? 11
    const destId = fixtures.CORRIDORS.find((c) => c.name === body.destination)?.id ?? 7
    return NextResponse.json(
      fixtures.getGreenCorridorPlan({
        origin_corridor: originId,
        dest_corridor: destId,
        priority: body.priority === 'vip' ? 'vip' : body.priority === 'ambulance' ? 'ambulance' : 'both',
      }),
    )
  }

  if (path === 'triage' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getTriage(body))
  }

  if (path === 'vision/verify' && req.method === 'POST') {
    return NextResponse.json(fixtures.getVisionVerify())
  }

  if (path.match(/^corridors\/\d+\/detail$/)) {
    const id = Number(path.split('/')[1])
    const detail = fixtures.getCorridorDetail(id, date, shift)
    if (!detail) return NextResponse.json({ error: 'not found' }, { status: 404 })
    return NextResponse.json(detail)
  }

  if (path.match(/^clearance\/\d+$/)) {
    const id = Number(path.split('/')[1])
    return NextResponse.json(fixtures.getClearance(id, sp.get('cause_group')))
  }

  if (path === 'bandobast' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(
      fixtures.getBandobast({
        event_type: body.event_type ?? 'match',
        corridor_id: body.venue_corridor ?? body.corridor_id ?? 4,
        expected_crowd: body.expected_crowd ?? body.crowd ?? 25000,
        date: body.date ?? date,
        shift: (body.shift ?? shift) as ShiftId,
        venue: body.venue,
      }),
    )
  }

  if (path === 'advisory' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(
      fixtures.getAdvisory({
        closed_corridor: body.closed_corridor,
        order_text: body.order_text,
        date: body.date ?? date,
        shift: (body.shift ?? shift) as ShiftId,
      }),
    )
  }

  if (path === 'integrations') return NextResponse.json(fixtures.getIntegrations())

  if (path === 'integrations/astram/status') {
    return NextResponse.json({
      connected: true,
      last_sync: new Date().toISOString(),
      feed: 'dataset-replay',
      mode: 'stub',
      push_queue_pending: 0,
    })
  }

  if (path === 'integrations/mappls/config') {
    return NextResponse.json({
      api_key_configured: false,
      tile_url: 'https://apis.mappls.com/advancedmaps/v1/{key}/tile/{z}/{x}/{y}.png',
      attribution: '© Mappls / Praharī',
      mode: 'stub',
      last_sync: new Date().toISOString(),
    })
  }

  if (path === 'integrations/hoysala/units') {
    return NextResponse.json(fixtures.getHoysalaUnits())
  }

  if (path === 'integrations/astram/push' && req.method === 'POST') {
    return NextResponse.json({ ok: true })
  }

  if (path === 'integrations/whatsapp/push' && req.method === 'POST') {
    return NextResponse.json({ ok: true })
  }

  if (path.startsWith('integrations/') && req.method === 'POST') {
    return NextResponse.json({ ok: true })
  }

  if (path === 'drift') return NextResponse.json(fixtures.getDriftFixture())
  if (path === 'rag/query' && req.method === 'POST') {
    const body = await req.json()
    return NextResponse.json(fixtures.getRagFixture(body.query ?? ''))
  }
  if (path === 'voice/status') {
    return NextResponse.json(fixtures.getVoiceStatusFixture())
  }
  if (path === 'voice/stt' && req.method === 'POST') {
    return NextResponse.json(fixtures.getVoiceSttFixture())
  }
  if (path === 'voice/tts' && req.method === 'POST') {
    return NextResponse.json(fixtures.getVoiceTtsFixture())
  }
  if (path === 'voice/transcribe' && req.method === 'POST') {
    return NextResponse.json(fixtures.getVoiceSttFixture())
  }
  if (path === 'voice/synthesize' && req.method === 'POST') {
    return NextResponse.json(fixtures.getVoiceTtsFixture())
  }

  return NextResponse.json({ error: 'not found' }, { status: 404 })
}

async function handler(req: NextRequest, ctx: { params: Promise<{ path: string[] }> }) {
  const { path: segments } = await ctx.params
  const path = segments.join('/')
  const proxied = await proxy(req, path)
  if (proxied) return proxied
  if (!ALLOW_FIXTURES) {
    return NextResponse.json(
      { error: 'backend_unreachable', detail: `Cannot reach ${BACKEND_URL}. Start the FastAPI backend.` },
      { status: 503, headers: { 'X-Backend-Connected': 'false' } },
    )
  }
  const fixture = await fixtureResponse(path, req)
  fixture.headers.set('X-Data-Source', 'fixtures')
  fixture.headers.set('X-Backend-Connected', 'false')
  return fixture
}

export const GET = handler
export const POST = handler
export const PUT = handler