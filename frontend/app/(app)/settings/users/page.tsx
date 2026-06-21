import { Panel } from '@/components/layout/page-scaffold'

const ROLES = [
  { role: 'Operator', routes: 'Command, Incidents, Diversions, Forecast' },
  { role: 'Inspector', routes: 'Deploy, Simulate, Briefing, Corridor' },
  { role: 'ACP', routes: 'Bandobast publish' },
  { role: 'DCP', routes: 'Analytics, Audit, Settings' },
]

export default function UsersSettingsPage() {
  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-[#9397A0]">
        Keycloak OIDC — deferred for contest (mock session active)
      </p>

      <Panel title="Roles & routes" bodyClassName="overflow-x-auto p-3">
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b border-[#EEF0F3] text-left text-[11px] text-[#9397A0]">
              <th className="pb-2 pr-4 font-medium">Role</th>
              <th className="pb-2 font-medium">Allowed routes</th>
            </tr>
          </thead>
          <tbody>
            {ROLES.map((r) => (
              <tr key={r.role} className="border-b border-[#F9FAFB] last:border-0">
                <td className="py-2.5 pr-4 font-semibold text-[#0A0B0D]">{r.role}</td>
                <td className="py-2.5 text-[#5B616E]">{r.routes}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  )
}