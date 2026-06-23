import type { AppRouterInstance } from 'next/dist/shared/lib/app-router-context.shared-runtime'

import { api } from '@/lib/api/client'
import { operationalHourEpoch } from '@/lib/replay'
import { useAlertStore } from '@/stores/alert-store'
import { useDeploymentStore } from '@/stores/deployment-store'
import { useMapStore } from '@/stores/map-store'
import { useReplayStore } from '@/stores/replay-store'
import { useUiStore } from '@/stores/ui-store'
import type { Corridor } from '@/types/api'
import type { VoiceCommand } from '@/types/voice'

export type VoiceExecutorResult = {
  executed: string[]
  errors: string[]
  needsUiConfirm?: boolean
  pending?: VoiceCommand
  prompt?: string
}

export type VoiceExecutorOpts = {
  router?: AppRouterInstance
  corridors?: Corridor[]
}

const HITL_CONFIRM_TYPES = new Set([
  'approve_action',
  'action_override',
  'close_corridor',
  'draft_advisory',
  'inject_scenario',
  'publish_plan',
  'approve_briefing',
])

const CORRIDOR_CMD_TYPES = new Set([
  'map_fly_to',
  'select_corridor',
  'close_corridor',
  'draft_advisory',
])

/** Seek replay clock by hour — frameHour syncs from snapshot (single writer). */
export function seekReplay(hour: number) {
  const date = useUiStore.getState().date
  useReplayStore.getState().seekReplay(operationalHourEpoch(date, hour))
}

export function commandsNeedCorridors(commands: VoiceCommand[]): boolean {
  for (const cmd of commands) {
    if (CORRIDOR_CMD_TYPES.has(cmd.type)) return true
    if (cmd.type === 'confirm_required' && CORRIDOR_CMD_TYPES.has(cmd.pending.type)) return true
  }
  return false
}

export function toConfirmedCommand(cmd: VoiceCommand): VoiceCommand {
  if (cmd.type === 'confirm_required') {
    const inner = cmd.pending
    if (HITL_CONFIRM_TYPES.has(inner.type)) {
      return { ...inner, confirmed: true } as VoiceCommand
    }
    return inner
  }
  if (HITL_CONFIRM_TYPES.has(cmd.type)) {
    return { ...cmd, confirmed: true } as VoiceCommand
  }
  return cmd
}

export function isConfirmUtterance(text: string): boolean {
  return /^(confirm|yes|proceed|okay|ok|हाँ|हां|ಸರಿ|ಹೌದು)$/i.test(text.trim())
}

function label(cmd: VoiceCommand): string {
  if (cmd.type === 'confirm_required') return 'confirm_required'
  const { type, ...rest } = cmd as VoiceCommand & Record<string, unknown>
  const parts = Object.entries(rest)
    .filter(([, v]) => v !== undefined)
    .map(([k, v]) => `${k}=${String(v)}`)
  return parts.length ? `${type}:${parts.join(',')}` : type
}

function hitlHalt(cmd: VoiceCommand, prompt: string): { halt: VoiceExecutorResult } {
  return {
    halt: {
      executed: [],
      errors: [],
      needsUiConfirm: true,
      pending: cmd,
      prompt,
    },
  }
}

async function executeOne(
  cmd: VoiceCommand,
  opts: VoiceExecutorOpts,
): Promise<{ executed?: string; error?: string; halt?: VoiceExecutorResult }> {
  switch (cmd.type) {
    case 'navigate': {
      if (!opts.router) return { error: 'navigate requires router' }
      opts.router.push(cmd.path)
      return { executed: label(cmd) }
    }

    case 'set_drawer': {
      useUiStore.getState().setDrawer(cmd.mode, cmd.open)
      return { executed: label(cmd) }
    }

    case 'map_fly_to': {
      const corridor = opts.corridors?.find((c) => c.id === cmd.corridor_id)
      if (!corridor) {
        return { error: `map_fly_to: corridor ${cmd.corridor_id} not found` }
      }
      useMapStore.getState().setViewport({
        longitude: corridor.lon,
        latitude: corridor.lat,
        zoom: 13,
      })
      return { executed: label(cmd) }
    }

    case 'set_frame_hour': {
      seekReplay(cmd.hour)
      return { executed: label(cmd) }
    }

    case 'toggle_layer': {
      useMapStore.getState().toggleLayer(cmd.layer)
      return { executed: label(cmd) }
    }

    case 'set_playing': {
      useReplayStore.getState().setPlaying(cmd.playing)
      return { executed: label(cmd) }
    }

    case 'set_speed': {
      useReplayStore.getState().setSpeed(cmd.speed)
      return { executed: label(cmd) }
    }

    case 'select_corridor': {
      useUiStore.getState().setSelectedCorridor(cmd.corridor_id)
      useUiStore.getState().setDrawer('detail', true)
      return { executed: label(cmd) }
    }

    case 'set_date': {
      useUiStore.getState().setDate(cmd.date)
      return { executed: label(cmd) }
    }

    case 'set_shift': {
      useUiStore.getState().setShift(cmd.shift)
      return { executed: label(cmd) }
    }

    case 'restart_replay': {
      useReplayStore.getState().restartReplay()
      return { executed: label(cmd) }
    }

    case 'seek_replay_t': {
      useReplayStore.getState().seekReplay(Date.parse(cmd.t))
      return { executed: label(cmd) }
    }

    case 'select_incident': {
      useUiStore.getState().setSelectedIncident(cmd.incident_id)
      useUiStore.getState().setDrawer('detail', true)
      return { executed: label(cmd) }
    }

    case 'set_layer': {
      useMapStore.getState().setLayer(cmd.layer, cmd.visible)
      return { executed: label(cmd) }
    }

    case 'ack_incident': {
      try {
        await api.ackIncident(cmd.incident_id)
      } catch {
        /* offline fallback — same path as incident-list */
      }
      useAlertStore.getState().acknowledge(cmd.incident_id)
      return { executed: label(cmd) }
    }

    case 'approve_action': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, `Approve action ${cmd.action_id}?`)
      }
      try {
        await api.approveAction(cmd.action_id)
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'approve_action failed'
        return { error: `approve_action:${cmd.action_id}: ${msg}` }
      }
    }

    case 'action_override': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, `Override action ${cmd.action_id}?`)
      }
      try {
        await api.overrideAction(cmd.action_id, cmd.reason)
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'action_override failed'
        return { error: `action_override:${cmd.action_id}: ${msg}` }
      }
    }

    case 'close_corridor': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, `Close corridor ${cmd.corridor_id}?`)
      }
      try {
        const ui = useUiStore.getState()
        const { p, tau, robust } = useDeploymentStore.getState()
        await api.closeCorridor({
          date: ui.date,
          shift: ui.shift,
          closed_corridor: cmd.corridor_id,
          p,
          tau,
          robust,
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'close_corridor failed'
        return { error: `close_corridor:${cmd.corridor_id}: ${msg}` }
      }
    }

    case 'draft_advisory': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, `Draft advisory for corridor ${cmd.corridor_id}?`)
      }
      try {
        const ui = useUiStore.getState()
        await api.draftAdvisory(cmd.corridor_id, {
          date: ui.date,
          shift: ui.shift,
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'draft_advisory failed'
        return { error: `draft_advisory:${cmd.corridor_id}: ${msg}` }
      }
    }

    case 'inject_scenario': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, `Inject ${cmd.kind} scenario?`)
      }
      try {
        const ui = useUiStore.getState()
        const { p, robust } = useDeploymentStore.getState()
        await api.injectScenario({
          kind: cmd.kind,
          ...(cmd.corridor_id != null ? { corridor_id: cmd.corridor_id } : {}),
          date: ui.date,
          shift: ui.shift,
          p,
          robust,
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'inject_scenario failed'
        return { error: `inject_scenario:${cmd.kind}: ${msg}` }
      }
    }

    case 'publish_plan': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, 'Publish the deployment plan?')
      }
      try {
        const ui = useUiStore.getState()
        const { placement } = useDeploymentStore.getState()
        await api.publishPlan({
          date: ui.date,
          shift: ui.shift,
          ...(placement && Object.keys(placement).length > 0 ? { placement } : {}),
          note: 'Voice publish plan',
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'publish_plan failed'
        return { error: `publish_plan: ${msg}` }
      }
    }

    case 'generate_bandobast': {
      try {
        const ui = useUiStore.getState()
        const corridorId = useUiStore.getState().selectedCorridor ?? 1
        await api.generateBandobast({
          event_type: 'rally',
          corridor_id: corridorId,
          expected_crowd: 25000,
          date: ui.date,
          shift: ui.shift,
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'generate_bandobast failed'
        return { error: `generate_bandobast: ${msg}` }
      }
    }

    case 'draft_order': {
      try {
        const ui = useUiStore.getState()
        await api.draftOrder({
          context_type: 'bandobast',
          date: ui.date,
          shift: ui.shift,
          payload: {
            corridor_id: cmd.corridor_id ?? useUiStore.getState().selectedCorridor,
          },
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'draft_order failed'
        return { error: `draft_order: ${msg}` }
      }
    }

    case 'approve_briefing': {
      if (!cmd.confirmed) {
        return hitlHalt(cmd, 'Approve the briefing?')
      }
      try {
        await api.approveBriefing()
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'approve_briefing failed'
        return { error: `approve_briefing: ${msg}` }
      }
    }

    case 'triage_incident': {
      try {
        await api.triage({ incident_id: cmd.incident_id })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'triage_incident failed'
        return { error: `triage_incident:${cmd.incident_id}: ${msg}` }
      }
    }

    case 'vision_verify': {
      try {
        await api.visionVerify({
          image_b64: 'stub-cctv-frame',
          claim: cmd.incident_id,
        })
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'vision_verify failed'
        return { error: `vision_verify:${cmd.incident_id}: ${msg}` }
      }
    }

    case 'confirm_required': {
      return hitlHalt(cmd.pending, cmd.prompt)
    }

    default: {
      const unknown = cmd as { type?: string }
      return { error: `unknown command type: ${unknown.type ?? 'undefined'}` }
    }
  }
}

/** Thin dispatcher — drives the same Zustand stores + api.* as UI buttons. No business logic. */
export async function executeVoiceCommands(
  commands: VoiceCommand[],
  opts: VoiceExecutorOpts = {},
): Promise<VoiceExecutorResult> {
  const executed: string[] = []
  const errors: string[] = []

  for (const cmd of commands) {
    const outcome = await executeOne(cmd, opts)
    if (outcome.halt) {
      return { ...outcome.halt, executed, errors }
    }
    if (outcome.executed) executed.push(outcome.executed)
    if (outcome.error) errors.push(outcome.error)
  }

  return { executed, errors }
}
