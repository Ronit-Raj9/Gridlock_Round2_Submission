'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { PanelLeft, PanelLeftClose } from 'lucide-react'
import { cn } from '@/lib/utils'
import { NAV_GROUPS, NAV_ITEMS } from '@/config/nav'
import { useUiStore } from '@/stores/ui-store'

export function AppSidebar() {
  const pathname = usePathname()
  const pinned = useUiStore((s) => s.sidebarPinned)
  const setPinned = useUiStore((s) => s.setSidebarPinned)

  return (
    <aside
      className={cn(
        'hidden md:flex shrink-0 flex-col border-r border-[#EEF0F3] bg-white transition-all duration-240',
        pinned ? 'w-60' : 'group w-16 hover:w-60',
      )}
      onMouseEnter={() => !pinned && setPinned(false)}
    >
      <div className="border-b border-[#EEF0F3] px-3 py-2.5">
        <Link href="/" className="flex items-center gap-2">
          <div className="flex h-7 w-7 shrink-0 items-center justify-center rounded-lg bg-[#0052FF] text-[11px] font-bold text-white">
            प
          </div>
          <div
            className={cn(
              'overflow-hidden transition-opacity',
              !pinned && 'w-0 opacity-0 group-hover:w-auto group-hover:opacity-100',
            )}
          >
            <p className="whitespace-nowrap text-[13px] font-semibold text-[#0A0B0D]">Praharī</p>
          </div>
        </Link>
      </div>

      <nav
        className={cn(
          'scroll-pane flex-1 space-y-3.5 overflow-y-auto px-2 py-2.5',
          '[scrollbar-width:thin] [scrollbar-color:#DCDFE4_transparent]',
          '[&::-webkit-scrollbar]:w-1.5',
          '[&::-webkit-scrollbar-thumb]:rounded-full [&::-webkit-scrollbar-thumb]:bg-[#DCDFE4]',
          '[&::-webkit-scrollbar-thumb:hover]:bg-[#C8CCD2]',
        )}
      >
        {NAV_GROUPS.map((group) => (
          <div key={group.id}>
            <p
              className={cn(
                'mb-1 px-3 text-[10px] font-medium uppercase tracking-wide text-[#9397A0]',
                !pinned && 'hidden group-hover:block',
              )}
            >
              {group.label}
            </p>
            {NAV_ITEMS.filter((n) => n.group === group.id).map((item) => {
              const active =
                pathname === item.href || (item.href !== '/' && pathname.startsWith(item.href))
              const Icon = item.icon
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    'relative mb-0.5 flex items-center gap-2 rounded-md px-3 py-1.5 text-[13px] transition-colors',
                    active
                      ? 'bg-[#EBF1FF] font-semibold text-[#0052FF] before:absolute before:left-0 before:top-1/2 before:h-4 before:w-0.5 before:-translate-y-1/2 before:rounded-full before:bg-[#0052FF]'
                      : 'text-[#5B616E] hover:bg-[#F9FAFB] hover:text-[#0A0B0D]',
                  )}
                >
                  <Icon className="h-4 w-4 shrink-0" strokeWidth={active ? 2.25 : 2} />
                  <span className={cn('truncate', !pinned && 'hidden group-hover:inline')}>
                    {item.label}
                  </span>
                </Link>
              )
            })}
          </div>
        ))}
      </nav>

      <div className="border-t border-[#EEF0F3] p-2">
        <button
          type="button"
          onClick={() => setPinned(!pinned)}
          aria-label={pinned ? 'Collapse sidebar' : 'Expand sidebar'}
          className={cn(
            'flex h-8 items-center justify-center gap-2 rounded-lg text-[#9397A0] transition-colors',
            'hover:bg-[#F9FAFB] hover:text-[#0052FF]',
            'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(0,82,255,0.15)]',
            pinned ? 'w-full px-3' : 'w-8 group-hover:w-full group-hover:px-3',
          )}
        >
          {pinned ? (
            <>
              <PanelLeftClose className="h-4 w-4 shrink-0" />
              <span className="text-[12px] font-medium">Collapse</span>
            </>
          ) : (
            <>
              <PanelLeft className="h-4 w-4 shrink-0" />
              <span className="hidden text-[12px] font-medium group-hover:inline">Expand</span>
            </>
          )}
        </button>
      </div>
    </aside>
  )
}