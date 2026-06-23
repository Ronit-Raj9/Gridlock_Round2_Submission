'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'
import { LayoutDashboard, Cloud, Users, AlertCircle, Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'
import { useDefaultDate } from '@/hooks/use-default-date'
import { VoiceContextProvider } from '@/hooks/use-voice-context'
import { AppSidebar } from './sidebar'
import { TopBar } from './top-bar'
import { RightDrawer } from './right-drawer'
import { DrawerEdgeTabs } from './drawer-toggle'
import { VoiceOrb } from '@/components/voice/voice-orb'


const MOBILE_NAV = [
  { href: '/', icon: LayoutDashboard, label: 'Home' },
  { href: '/forecast', icon: Cloud, label: 'Risk' },
  { href: '/deploy', icon: Users, label: 'Deploy' },
  { href: '/incidents', icon: AlertCircle, label: 'Alerts' },
  { href: '/copilot', icon: Sparkles, label: 'AI' },
]

export function AppShell({ children }: { children: React.ReactNode }) {
  const pathname = usePathname()
  useDefaultDate()

  return (
    <VoiceContextProvider>
      <div className="flex h-screen overflow-hidden bg-white">
        <AppSidebar />
        <div className="flex flex-1 flex-col min-w-0">
          <TopBar />
          <div className="flex flex-1 min-h-0 overflow-hidden bg-[#F9FAFB]">
            <main className="flex h-full min-h-0 min-w-0 flex-1 flex-col overflow-hidden pb-16 md:pb-0">
              {children}
            </main>
            <RightDrawer />
            <DrawerEdgeTabs />
          </div>
          <nav className="md:hidden fixed bottom-0 inset-x-0 z-50 border-t border-[#EEF0F3] bg-white flex justify-around py-2">
            {MOBILE_NAV.map((item) => {
              const active = pathname === item.href
              const Icon = item.icon
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={cn(
                    'flex flex-col items-center gap-0.5 px-2 text-[10px] font-medium',
                    active ? 'text-[#0052FF]' : 'text-[#9397A0]',
                  )}
                >
                  <Icon className="h-5 w-5" />
                  {item.label}
                </Link>
              )
            })}
          </nav>
        </div>
        <VoiceOrb />
      </div>
    </VoiceContextProvider>
  )
}