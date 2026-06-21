'use client'

import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { toast } from 'sonner'
import { api } from '@/lib/api/client'
import { useShiftContext } from '@/hooks/use-shift-context'
import { Card, PillButton } from '@/components/coinbase/primitives'
import type { AdvisoryRes } from '@/types/api'

interface AdvisoryPreviewProps {
  closedCorridor?: number
  orderText?: string
  title?: string
}

export function AdvisoryPreview({ closedCorridor, orderText, title = 'Public advisory draft' }: AdvisoryPreviewProps) {
  const { date, shift } = useShiftContext()
  const [preview, setPreview] = useState<AdvisoryRes | null>(null)
  const [edited, setEdited] = useState('')

  const genMut = useMutation({
    mutationFn: () =>
      api.advisory({
        closed_corridor: closedCorridor,
        order_text: orderText,
        date,
        shift,
      }),
    onSuccess: (res) => {
      setPreview(res)
      setEdited(res.text)
      toast.success('Advisory draft generated')
    },
    onError: () => toast.error('Advisory generation failed'),
  })

  return (
    <Card className="p-5 space-y-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="font-semibold">{title}</h3>
        <PillButton size="sm" onClick={() => genMut.mutate()} disabled={genMut.isPending}>
          {genMut.isPending ? '…' : 'Generate advisory'}
        </PillButton>
      </div>

      {preview && (
        <>
          <div className="flex flex-wrap gap-2 text-xs">
            {(preview.channels ?? []).map((c) => (
              <span key={c} className="px-2 py-1 rounded-full bg-[#F9FAFB] text-[#5B616E]">
                {c}
              </span>
            ))}
            {(preview.hashtags ?? []).map((h) => (
              <span key={h} className="px-2 py-1 rounded-full bg-[#EBF1FF] text-[#0052FF]">
                {h}
              </span>
            ))}
          </div>
          <textarea
            value={edited}
            onChange={(e) => setEdited(e.target.value)}
            rows={8}
            className="w-full rounded-2xl border border-[#EEF0F3] p-4 text-sm font-mono leading-relaxed resize-y"
          />
          <p className="text-xs text-[#9397A0]">
            Mode: {preview.mode ?? 'template'} · Proposal — edit before posting to @blrcitytraffic
          </p>
          <PillButton
            variant="outline"
            size="sm"
            onClick={() => {
              navigator.clipboard.writeText(edited)
              toast.success('Copied to clipboard')
            }}
          >
            Copy for X/WhatsApp
          </PillButton>
        </>
      )}

      {!preview && (
        <p className="text-sm text-[#9397A0]">
          Auto-draft closures, timings, alternates & parking from the diversion or bandobast plan.
        </p>
      )}
    </Card>
  )
}