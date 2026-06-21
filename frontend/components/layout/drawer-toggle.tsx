'use client'

import { Bell, ListChecks } from 'lucide-react'
import { usePathname } from 'next/navigation'
import { cn } from '@/lib/utils'
import { useUiStore } from '@/stores/ui-store'
import { useAlertStore } from '@/stores/alert-store'
import { useActions } from '@/hooks/use-actions'

/** Edge tabs + top-bar affordances to reopen a closed right drawer. */
export function DrawerEdgeTabs() {
  const pathname = usePathname()
  const { drawer, drawerOpen, setDrawer } = useUiStore()
  const unread = useAlertStore((s) => s.unread)
  const { data: actionsRes } = useActions()
  const pendingCount = actionsRes?.actions?.length ?? 0

  if (drawerOpen && drawer) return null

  const onCommandCenter = pathname === '/'

  return (
    <div
      className={cn(
        'pointer-events-none fixed right-0 top-1/2 z-30 hidden -translate-y-1/2 flex-col gap-1.5 lg:flex',
        onCommandCenter ? 'pr-0' : 'pr-0',
      )}
    >
      <button
        type="button"
        onClick={() => setDrawer('actions', true)}
        className="pointer-events-auto flex items-center gap-1.5 rounded-l-xl border border-r-0 border-[#EEF0F3] bg-white py-2.5 pl-3 pr-2 shadow-[0_2px_12px_rgba(10,11,13,0.08)] transition-colors hover:bg-[#EBF1FF] hover:text-[#0052FF]"
        aria-label="Open action queue"
      >
        <ListChecks className="h-4 w-4 text-[#0052FF]" />
        <span className="text-xs font-semibold text-[#0A0B0D]">Actions</span>
        {pendingCount > 0 && (
          <span className="rounded-full bg-[#0052FF] px-1.5 py-0.5 text-[10px] font-bold text-white tabular-nums">
            {pendingCount}
          </span>
        )}
      </button>

      <button
        type="button"
        onClick={() => setDrawer('incidents', true)}
        className="pointer-events-auto relative flex items-center gap-1.5 rounded-l-xl border border-r-0 border-[#EEF0F3] bg-white py-2.5 pl-3 pr-2 shadow-[0_2px_12px_rgba(10,11,13,0.08)] transition-colors hover:bg-[#FFF4EC]"
        aria-label="Open live alerts"
      >
        <Bell className="h-4 w-4 text-[#ED702F]" />
        <span className="text-xs font-semibold text-[#0A0B0D]">Alerts</span>
        {unread > 0 && (
          <span className="rounded-full bg-[#CF202F] px-1.5 py-0.5 text-[10px] font-bold text-white tabular-nums">
            {unread}
          </span>
        )}
      </button>
    </div>
  )
}