'use client'

import { Bell, ListChecks, Menu } from 'lucide-react'
import { useQuery } from '@tanstack/react-query'
import { DEMO_DATES, SHIFTS } from '@/config/constants'
import { api } from '@/lib/api/client'
import { formatDate } from '@/lib/format'
import { useUiStore } from '@/stores/ui-store'
import { useAlertStore } from '@/stores/alert-store'
import { useConnection } from '@/hooks/use-connection'
import { useActions } from '@/hooks/use-actions'
import { cn } from '@/lib/utils'
import type { ShiftId } from '@/types/domain'
import { PillButton } from '@/components/coinbase/primitives'

export function TopBar() {
  const { date, shift, setDate, setShift, user, drawer, drawerOpen, setDrawer } = useUiStore()
  const unread = useAlertStore((s) => s.unread)
  const { live, source } = useConnection()
  const { data: actionsRes } = useActions()
  const pendingCount = actionsRes?.actions?.length ?? 0
  const { data: framesMeta } = useQuery({
    queryKey: ['frames-init'],
    queryFn: () => api.frames(DEMO_DATES[0]),
    staleTime: 60_000,
  })
  // Prefer the replay event dates (all selectable); fall back to frames / static.
  const { data: eventsMeta } = useQuery({
    queryKey: ['events-meta'],
    queryFn: api.eventsMeta,
    staleTime: 5 * 60_000,
    retry: 0,
  })
  const demoDates = eventsMeta?.dates?.length
    ? eventsMeta.dates
    : framesMeta?.meta?.demo_dates ?? DEMO_DATES

  return (
    <header className="flex h-12 shrink-0 items-center gap-2 border-b border-[#EEF0F3] bg-white px-4 lg:gap-3 lg:px-5">
      <button type="button" className="rounded-md p-2 hover:bg-[#F9FAFB] md:hidden" aria-label="Menu">
        <Menu className="h-5 w-5 text-[#5B616E]" />
      </button>

      <div className="flex items-center gap-2">
        <select
          value={date}
          onChange={(e) => setDate(e.target.value)}
          className="h-8 rounded-lg border border-[#EEF0F3] bg-[#F9FAFB] px-2.5 text-sm font-medium text-[#0A0B0D] transition-colors hover:border-[#DCDFE4] focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]"
          aria-label="Date"
        >
          {demoDates.map((d) => (
            <option key={d} value={d}>
              {formatDate(d)}
            </option>
          ))}
        </select>
        <select
          value={shift}
          onChange={(e) => setShift(Number(e.target.value) as ShiftId)}
          className="h-8 rounded-lg border border-[#EEF0F3] bg-[#F9FAFB] px-2.5 text-sm font-medium text-[#0A0B0D] transition-colors hover:border-[#DCDFE4] focus:border-[#0052FF] focus:outline-none focus:ring-2 focus:ring-[rgba(0,82,255,0.15)]"
          aria-label="Shift"
        >
          {([1, 2, 3] as ShiftId[]).map((s) => (
            <option key={s} value={s}>
              {SHIFTS[s].label} {SHIFTS[s].hours}
            </option>
          ))}
        </select>
      </div>

      <div className="flex-1" />

      <span
        title={
          live && source === 'live'
            ? 'LIVE · dataset replay (ASTraM 2023-11 → 2024-04, no live feed)'
            : source === 'fixtures'
              ? 'Demo fixtures'
              : 'Backend offline'
        }
        className={`inline-flex h-7 items-center gap-1.5 rounded-full px-2.5 text-xs font-medium ${
          live && source === 'live'
            ? 'bg-[#EBF1FF] text-[#0052FF]'
            : source === 'fixtures'
              ? 'bg-[#FFF4EC] text-[#ED702F]'
              : 'bg-[#F9FAFB] text-[#9397A0]'
        }`}
      >
        <span
          className={`h-1.5 w-1.5 rounded-full ${
            live && source === 'live'
              ? 'bg-[#0052FF]'
              : source === 'fixtures'
                ? 'bg-[#ED702F]'
                : 'bg-[#9397A0]'
          }`}
        />
        {live && source === 'live' ? 'Live · replay' : source === 'fixtures' ? 'Demo' : 'Offline'}
      </span>

      <button
        type="button"
        onClick={() => setDrawer('actions', true)}
        className={cn(
          'relative hidden h-8 items-center gap-1.5 rounded-lg px-2.5 text-sm font-medium transition-colors lg:flex',
          drawer === 'actions' && drawerOpen
            ? 'bg-[#EBF1FF] text-[#0052FF]'
            : 'text-[#5B616E] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]',
        )}
        aria-label="Open action queue"
      >
        <ListChecks className="h-4 w-4" />
        Actions
        {pendingCount > 0 && (
          <span className="rounded-full bg-[#0052FF] px-1.5 py-0.5 text-[10px] font-bold text-white tabular-nums">
            {pendingCount}
          </span>
        )}
      </button>

      <button
        type="button"
        onClick={() => setDrawer('incidents', true)}
        className={cn(
          'relative flex h-8 w-8 items-center justify-center rounded-lg transition-colors lg:w-auto lg:gap-1.5 lg:px-2.5 lg:text-sm lg:font-medium',
          drawer === 'incidents' && drawerOpen
            ? 'bg-[#FFF4EC] text-[#ED702F]'
            : 'text-[#5B616E] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]',
        )}
        aria-label="Open live alerts"
      >
        <Bell className="h-4 w-4" />
        <span className="hidden lg:inline">Alerts</span>
        {unread > 0 && (
          <span className="absolute -right-0.5 -top-0.5 flex h-4 min-w-4 items-center justify-center rounded-full bg-[#CF202F] px-1 text-[10px] font-bold text-white lg:static lg:ml-0">
            {unread}
          </span>
        )}
      </button>

      <PillButton variant="outline" size="sm" onClick={() => setDrawer('copilot')}>
        Copilot
      </PillButton>

      <div className="flex items-center gap-2 border-l border-[#EEF0F3] pl-3">
        <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-[#0052FF] text-[10px] font-bold text-white">
          {user.badge}
        </div>
        <div className="hidden xl:block">
          <p className="text-sm font-medium leading-tight text-[#0A0B0D]">{user.name}</p>
          <p className="text-xs text-[#9397A0]">{user.role}</p>
        </div>
      </div>
    </header>
  )
}
