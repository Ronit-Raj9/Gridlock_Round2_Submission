import {
  LayoutDashboard,
  Cloud,
  Users,
  AlertCircle,
  Bell,
  Navigation,
  Zap,
  FlaskConical,
  BookOpen,
  Shield,
  BarChart3,
  ClipboardCheck,
  Sparkles,
  Settings,
  MapPin,
  Plug,
  Activity,
  FileText,
  type LucideIcon,
} from 'lucide-react'

export interface NavItem {
  label: string
  href: string
  icon: LucideIcon
  group: 'operate' | 'plan' | 'decide' | 'review' | 'settings'
}

export const NAV_ITEMS: NavItem[] = [
  { label: 'Command Center', href: '/', icon: LayoutDashboard, group: 'operate' },
  { label: 'Incidents', href: '/incidents', icon: AlertCircle, group: 'operate' },
  { label: 'Surge', href: '/surge', icon: Zap, group: 'operate' },
  { label: 'Diversions', href: '/diversions', icon: Navigation, group: 'operate' },
  { label: 'Forecast', href: '/forecast', icon: Cloud, group: 'plan' },
  { label: 'Deploy', href: '/deploy', icon: Users, group: 'plan' },
  { label: 'Simulate', href: '/simulate', icon: FlaskConical, group: 'plan' },
  { label: 'Bandobast', href: '/bandobast', icon: Shield, group: 'plan' },
  { label: 'Briefing', href: '/briefing', icon: BookOpen, group: 'decide' },
  { label: 'Copilot', href: '/copilot', icon: Sparkles, group: 'decide' },
  { label: 'Analytics', href: '/analytics', icon: BarChart3, group: 'review' },
  { label: 'After-Action', href: '/post-event', icon: ClipboardCheck, group: 'review' },
  { label: 'Settings', href: '/settings', icon: Settings, group: 'review' },
  { label: 'Field', href: '/field', icon: MapPin, group: 'review' },
  { label: 'Integrations', href: '/settings/integrations', icon: Plug, group: 'settings' },
  { label: 'Drift', href: '/settings/drift', icon: Activity, group: 'settings' },
  { label: 'SOP', href: '/settings/sop', icon: FileText, group: 'settings' },
  { label: 'Alert settings', href: '/settings/alerts', icon: Bell, group: 'settings' },
]

export const NAV_GROUPS = [
  { id: 'operate' as const, label: 'Operate' },
  { id: 'plan' as const, label: 'Plan' },
  { id: 'decide' as const, label: 'Decide' },
  { id: 'review' as const, label: 'Review' },
  { id: 'settings' as const, label: 'Settings' },
]