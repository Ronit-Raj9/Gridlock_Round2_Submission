import Link from 'next/link'
import { ChevronRight } from 'lucide-react'

const LINKS = [
  { href: '/settings/integrations', title: 'Integrations', desc: 'ASTraM, Mappls, Hoysala AVL, WhatsApp' },
  { href: '/settings/drift', title: 'Drift monitor', desc: 'Data & prediction drift (F38)' },
  { href: '/settings/sop', title: 'SOP playbook', desc: 'Cited RAG for diversion protocols (F24)' },
  { href: '/settings/green-corridor', title: 'Green corridor', desc: 'VIP vs ambulance conflict resolver (F29)' },
  { href: '/settings/alerts', title: 'Alert settings', desc: 'Tier thresholds & ack fatigue (F15)' },
  { href: '/settings/transparency', title: 'Model transparency', desc: 'Model card, DPDP — predicts roads not persons' },
  { href: '/settings/audit', title: 'Audit log', desc: 'Hash-chained HITL decisions' },
  { href: '/settings/users', title: 'Users & RBAC', desc: 'Keycloak OIDC (mock session active)' },
  { href: '/settings/model', title: 'Model registry', desc: 'Version, metrics, retrain triggers' },
]

export default function SettingsPage() {
  return (
    <div className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
      {LINKS.map((item) => (
        <Link
          key={item.href}
          href={item.href}
          className="group flex items-center justify-between gap-2 rounded-xl border border-[#EEF0F3] bg-white px-3 py-2.5 shadow-[0_1px_2px_rgba(10,11,13,0.04)] transition-colors hover:border-[#DCDFE4] hover:bg-[#F9FAFB]"
        >
          <div className="min-w-0">
            <p className="text-[13px] font-semibold text-[#0A0B0D]">{item.title}</p>
            <p className="mt-0.5 truncate text-[11px] text-[#9397A0]">{item.desc}</p>
          </div>
          <ChevronRight className="h-4 w-4 shrink-0 text-[#9397A0] transition-colors group-hover:text-[#0052FF]" />
        </Link>
      ))}
    </div>
  )
}