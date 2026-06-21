'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { cn } from '@/lib/utils'

const TABS = [
  { href: '/settings', label: 'Overview' },
  { href: '/settings/users', label: 'Users' },
  { href: '/settings/model', label: 'Model' },
  { href: '/settings/integrations', label: 'Integrations' },
  { href: '/settings/drift', label: 'Drift' },
  { href: '/settings/sop', label: 'SOP' },
  { href: '/settings/green-corridor', label: 'Green corridor' },
  { href: '/settings/alerts', label: 'Alerts' },
  { href: '/settings/audit', label: 'Audit' },
  { href: '/settings/transparency', label: 'Transparency' },
]

export default function SettingsLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()

  return (
    <div className="flex h-full min-h-0 flex-col gap-2 overflow-hidden p-3 lg:gap-2.5 lg:p-4">
      <header className="shrink-0">
        <h1 className="text-base font-bold tracking-tight text-[#0A0B0D] lg:text-lg">Settings</h1>
        <p className="text-[11px] text-[#9397A0]">Admin & configuration</p>
      </header>

      <nav
        className={cn(
          'flex shrink-0 gap-1 overflow-x-auto pb-0.5',
          '[scrollbar-width:none] [&::-webkit-scrollbar]:hidden',
        )}
      >
        {TABS.map((t) => {
          const active = pathname === t.href
          return (
            <Link
              key={t.href}
              href={t.href}
              className={cn(
                'shrink-0 rounded-md px-2.5 py-1 text-[11px] font-medium transition-colors',
                active
                  ? 'bg-[#EBF1FF] text-[#0052FF]'
                  : 'text-[#9397A0] hover:bg-[#F9FAFB] hover:text-[#5B616E]',
              )}
            >
              {t.label}
            </Link>
          )
        })}
      </nav>

      <div className="scroll-pane min-h-0 flex-1">{children}</div>
    </div>
  )
}