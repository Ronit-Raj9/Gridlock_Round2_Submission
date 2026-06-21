import type { AppRouterInstance } from 'next/dist/shared/lib/app-router-context.shared-runtime'

import { api } from '@/lib/api/client'
import { useAlertStore } from '@/stores/alert-store'
import { useMapStore } from '@/stores/map-store'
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

function label(cmd: VoiceCommand): string {
  switch (cmd.type) {
    case 'navigate':
      return `navigate:${cmd.path}`
    case 'set_drawer':
      return `set_drawer:${cmd.mode}:${cmd.open}`
    case 'map_fly_to':
      return `map_fly_to:${cmd.corridor_id}`
    case 'set_frame_hour':
      return `set_frame_hour:${cmd.hour}`
    case 'toggle_layer':
      return `toggle_layer:${cmd.layer}`
    case 'ack_incident':
      return `ack_incident:${cmd.incident_id}`
    case 'approve_action':
      return `approve_action:${cmd.action_id}`
    case 'action_override':
      return `action_override:${cmd.action_id}`
    case 'confirm_required':
      return 'confirm_required'
    default:
      return 'unknown'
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
      useMapStore.getState().setFrameHour(cmd.hour)
      return { executed: label(cmd) }
    }

    case 'toggle_layer': {
      useMapStore.getState().toggleLayer(cmd.layer)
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
        return {
          halt: {
            executed: [],
            errors: [],
            needsUiConfirm: true,
            pending: cmd,
            prompt: `Approve action ${cmd.action_id}?`,
          },
        }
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
        return {
          halt: {
            executed: [],
            errors: [],
            needsUiConfirm: true,
            pending: cmd,
            prompt: `Override action ${cmd.action_id}?`,
          },
        }
      }
      try {
        await api.overrideAction(cmd.action_id, cmd.reason)
        return { executed: label(cmd) }
      } catch (e) {
        const msg = e instanceof Error ? e.message : 'action_override failed'
        return { error: `action_override:${cmd.action_id}: ${msg}` }
      }
    }

    case 'confirm_required': {
      return {
        halt: {
          executed: [],
          errors: [],
          needsUiConfirm: true,
          pending: cmd.pending,
          prompt: cmd.prompt,
        },
      }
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