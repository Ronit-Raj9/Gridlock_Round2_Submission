'use client'

import { useQuery } from '@tanstack/react-query'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'

export default function AuditPage() {
  const { data, isLoading } = useQuery({
    queryKey: ['audit'],
    queryFn: () => api.audit(100),
  })

  return (
    <div className="flex flex-col gap-2">
      <Panel
        title="Audit log"
        meta={
          data?.integrity ? (
            <span className="text-[10px] font-medium text-[#098551]">✓ Integrity verified</span>
          ) : (
            <span className="text-[10px] text-[#9397A0]">Checking…</span>
          )
        }
        bodyClassName="overflow-x-auto p-3"
      >
        <p className="mb-2 text-[10px] text-[#9397A0]">GET /audit — hash-chained HITL decisions</p>
        {isLoading ? (
          <p className="text-[11px] text-[#9397A0]">Loading audit entries…</p>
        ) : (
          <table className="w-full text-[11px]">
            <thead>
              <tr className="border-b border-[#EEF0F3] text-left text-[10px] text-[#9397A0]">
                <th className="pb-2 pr-4 font-medium">Event</th>
                <th className="pb-2 pr-4 font-medium">When</th>
                <th className="pb-2 font-medium">Hash</th>
              </tr>
            </thead>
            <tbody>
              {(data?.entries ?? []).map((e) => (
                <tr key={e.hash} className="border-b border-[#F9FAFB] last:border-b-0">
                  <td className="py-2 pr-4 font-medium text-[#0A0B0D]">{e.action}</td>
                  <td className="whitespace-nowrap py-2 pr-4 text-[#9397A0]">{e.ts}</td>
                  <td className="font-mono text-[10px] text-[#5B616E]">{e.hash.slice(0, 12)}…</td>
                </tr>
              ))}
              {data?.entries?.length === 0 && (
                <tr>
                  <td colSpan={3} className="py-6 text-center text-[11px] text-[#9397A0]">
                    No audit entries yet — publish a deployment or acknowledge an incident.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        )}
      </Panel>
    </div>
  )
}