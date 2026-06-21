'use client'

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Plug, RefreshCw, Send } from 'lucide-react'
import { api } from '@/lib/api/client'
import { PillButton } from '@/components/coinbase/primitives'
import { Panel } from '@/components/layout/page-scaffold'
import { formatTime } from '@/lib/format'

function StatusPill({ status }: { status: string }) {
  const color =
    status === 'connected' ? '#098551' : status === 'degraded' ? '#ED702F' : '#CF202F'
  return (
    <span
      className="rounded-full px-2 py-0.5 text-[10px] font-semibold capitalize"
      style={{ background: `${color}18`, color }}
    >
      {status}
    </span>
  )
}

export default function IntegrationsPage() {
  const qc = useQueryClient()
  const { data, isLoading } = useQuery({
    queryKey: ['integrations'],
    queryFn: api.integrations,
  })

  const sync = useMutation({
    mutationFn: (provider: string) => api.integrationSync(provider),
    onSuccess: (_, provider) => {
      toast.success(`${provider} sync queued`)
      qc.invalidateQueries({ queryKey: ['integrations'] })
    },
    onError: () => toast.error('Sync failed'),
  })

  const notify = useMutation({
    mutationFn: (provider: string) => api.integrationNotify(provider),
    onSuccess: (_, provider) => toast.success(`${provider} notification sent`),
    onError: () => toast.error('Send failed'),
  })

  if (isLoading) {
    return (
      <Panel bodyClassName="p-3">
        <p className="text-xs text-[#9397A0]">Loading integration status…</p>
      </Panel>
    )
  }

  return (
    <div className="flex flex-col gap-2">
      <p className="text-[11px] text-[#9397A0]">
        ASTraM · Mappls · Hoysala AVL · WhatsApp — production stubs
      </p>

      <div className="grid gap-2 md:grid-cols-2">
        {(data?.integrations ?? []).map((integ) => (
          <Panel key={integ.id} bodyClassName="space-y-3 p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="flex min-w-0 items-center gap-2.5">
                <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#EBF1FF]">
                  <Plug className="h-4 w-4 text-[#0052FF]" />
                </div>
                <div className="min-w-0">
                  <h3 className="truncate text-[13px] font-semibold text-[#0A0B0D]">{integ.name}</h3>
                  <p className="text-[11px] text-[#9397A0]">Last sync {formatTime(integ.last_sync)}</p>
                </div>
              </div>
              <StatusPill status={integ.status} />
            </div>

            <p className="text-xs leading-relaxed text-[#5B616E]">{integ.description}</p>

            {integ.units && (
              <p className="text-[11px] text-[#9397A0]">
                {integ.units.length} Hoysala units tracked (AVL mock)
              </p>
            )}

            <div className="flex flex-wrap gap-1.5 border-t border-[#EEF0F3] pt-2.5">
              {integ.id === 'astram' && (
                <PillButton
                  size="sm"
                  className="h-7 px-3 text-xs"
                  onClick={() => sync.mutate('astram')}
                  disabled={sync.isPending}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Push to ASTraM
                </PillButton>
              )}
              {integ.id === 'whatsapp' && (
                <PillButton
                  size="sm"
                  className="h-7 px-3 text-xs"
                  onClick={() => notify.mutate('whatsapp')}
                  disabled={notify.isPending}
                >
                  <Send className="h-3.5 w-3.5" />
                  Send WhatsApp
                </PillButton>
              )}
              {integ.id !== 'astram' && integ.id !== 'whatsapp' && (
                <PillButton
                  size="sm"
                  variant="secondary"
                  className="h-7 px-3 text-xs"
                  onClick={() => sync.mutate(integ.id)}
                  disabled={sync.isPending}
                >
                  <RefreshCw className="h-3.5 w-3.5" />
                  Sync now
                </PillButton>
              )}
            </div>
          </Panel>
        ))}
      </div>
    </div>
  )
}