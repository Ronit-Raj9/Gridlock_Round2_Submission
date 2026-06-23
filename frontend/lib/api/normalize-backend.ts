import type { CloseCorridorReq, CloseCorridorRes, DraftOrderReq, DraftOrderRes } from '@/types/api'

type BackendCloseCorridorReq = {
  date: string
  shift: number
  corridor: number
  p: number
  robust?: boolean
}

export type BackendCloseCorridorRes = {
  closed_corridor?: number
  placement: Record<string, number>
  coverage_pct: number
  exp_resp_min: number | null
  baseline_coverage_pct: number
  baseline_exp_resp_min: number | null
  delta_coverage?: number
  delta_resp?: number | null
  coverage_delta?: number
  resp_delta?: number
  diversion: CloseCorridorRes['diversion']
  basis?: string
  proposal?: boolean
}

export function buildCloseCorridorBackendReq(body: CloseCorridorReq): BackendCloseCorridorReq {
  return {
    date: body.date,
    shift: body.shift,
    corridor: body.closed_corridor,
    p: body.p,
    robust: body.robust,
  }
}

export function normalizeCloseCorridorRes(
  raw: BackendCloseCorridorRes,
  fallbackCorridor?: number,
): CloseCorridorRes {
  return {
    closed_corridor: raw.closed_corridor ?? fallbackCorridor ?? 0,
    placement: raw.placement,
    coverage_pct: raw.coverage_pct,
    exp_resp_min: raw.exp_resp_min ?? 0,
    baseline_coverage_pct: raw.baseline_coverage_pct,
    baseline_exp_resp_min: raw.baseline_exp_resp_min ?? 0,
    coverage_delta: raw.coverage_delta ?? raw.delta_coverage ?? 0,
    resp_delta: raw.resp_delta ?? raw.delta_resp ?? 0,
    diversion: raw.diversion,
    basis: raw.basis ?? 'LEARNED+PRESCRIBED',
    proposal: raw.proposal ?? true,
  }
}

type BackendDraftOrderReq = {
  date?: string
  shift?: number
  type: string
  corridor?: number
  event?: string
}

export type BackendDraftOrderRes = DraftOrderRes & {
  type?: string
  mode?: string
}

export function buildDraftOrderBackendReq(body: DraftOrderReq): BackendDraftOrderReq {
  const payload = body.payload ?? {}
  const corridor =
    (payload.venue_corridor as number | undefined) ??
    (payload.corridor as number | undefined) ??
    (payload.corridor_id as number | undefined)
  const event =
    (payload.event_type as string | undefined) ??
    (payload.event as string | undefined)

  const type =
    body.context_type === 'diversion' ? 'deployment' : body.context_type

  return {
    date: body.date,
    shift: body.shift,
    type,
    corridor,
    event,
  }
}

export function normalizeDraftOrderRes(raw: BackendDraftOrderRes): DraftOrderRes {
  return {
    order_text: raw.order_text,
    title: raw.title ?? `Draft order — ${raw.type ?? 'deployment'}`,
    language: raw.language ?? 'en',
    proposal: raw.proposal ?? true,
    basis: raw.basis ?? 'LEARNED+PRESCRIBED',
  }
}
