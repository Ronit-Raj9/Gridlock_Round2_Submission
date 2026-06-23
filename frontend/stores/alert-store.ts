import { create } from 'zustand'
import type { AlertTier, Incident } from '@/types/api'

export function normalizeTier(tier: string): AlertTier {
  if (tier === 'critical') return 'critical'
  if (tier === 'high' || tier === 'warning') return 'warning'
  return 'watch'
}

interface AlertState {
  incidents: Incident[]
  unread: number
  dismissed: Set<string>
  toastQueue: Incident[]
  setIncidents: (incidents: Incident[]) => void
  addIncident: (incident: Incident) => void
  acknowledge: (id: string) => void
  dismiss: (id: string) => void
  popToast: () => Incident | undefined
  clearToasts: () => void
  /** Drop incidents/toasts on date/shift change (replay context reset). */
  reset: () => void
}

export const useAlertStore = create<AlertState>((set, get) => ({
  incidents: [],
  unread: 0,
  dismissed: new Set<string>(),
  toastQueue: [],
  setIncidents: (incidents) =>
    set({
      incidents,
      unread: incidents.filter((i) => !i.acked && !get().dismissed.has(i.id)).length,
    }),
  addIncident: (incident) =>
    set((s) => {
      if (s.incidents.some((i) => i.id === incident.id) || s.dismissed.has(incident.id)) return s
      const incidents = [incident, ...s.incidents]
      const toastQueue = incident.acked ? s.toastQueue : [incident, ...s.toastQueue].slice(0, 5)
      return {
        incidents,
        toastQueue,
        unread: incidents.filter((i) => !i.acked && !s.dismissed.has(i.id)).length,
      }
    }),
  acknowledge: (id) =>
    set((s) => {
      const incidents = s.incidents.map((i) => (i.id === id ? { ...i, acked: true } : i))
      return { incidents, unread: incidents.filter((i) => !i.acked && !s.dismissed.has(i.id)).length }
    }),
  dismiss: (id) =>
    set((s) => {
      const dismissed = new Set(s.dismissed)
      dismissed.add(id)
      const incidents = s.incidents.map((i) => (i.id === id ? { ...i, acked: true } : i))
      return {
        dismissed,
        incidents,
        toastQueue: s.toastQueue.filter((t) => t.id !== id),
        unread: incidents.filter((i) => !i.acked && !dismissed.has(i.id)).length,
      }
    }),
  popToast: () => {
    const { toastQueue } = get()
    if (toastQueue.length === 0) return undefined
    const [head, ...rest] = toastQueue
    set({ toastQueue: rest })
    return head
  },
  clearToasts: () => set({ toastQueue: [] }),
  reset: () =>
    set({
      incidents: [],
      unread: 0,
      dismissed: new Set<string>(),
      toastQueue: [],
    }),
}))