'use client'

import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { BookOpen, Search } from 'lucide-react'
import { api } from '@/lib/api/client'
import { Panel } from '@/components/layout/page-scaffold'
import { PillButton } from '@/components/coinbase/primitives'

const SUGGESTIONS = [
  'Protocol for tanker spill on flyover?',
  'VIP vs ambulance green corridor conflict?',
  'Barricade zones for unplanned closure?',
]

export default function SopPage() {
  const [query, setQuery] = useState('')
  const rag = useMutation({ mutationFn: api.ragQuery })

  return (
    <div className="flex flex-col gap-2">
      <Panel
        title="SOP playbook"
        meta={
          <span className="text-[10px] text-[#9397A0]">F24 — cited RAG query stub (pgvector production)</span>
        }
        bodyClassName="space-y-3 px-3 py-2.5"
      >
        <div className="flex gap-2">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#9397A0]" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask about diversion, barricade, or green corridor protocol…"
              className="h-9 w-full rounded-full border border-[#DCDFE4] pl-9 pr-3 text-xs"
              onKeyDown={(e) => e.key === 'Enter' && query.length >= 3 && rag.mutate(query)}
            />
          </div>
          <PillButton
            size="sm"
            className="h-9 shrink-0 px-3 text-xs"
            onClick={() => query.length >= 3 && rag.mutate(query)}
            disabled={query.length < 3 || rag.isPending}
          >
            Query
          </PillButton>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {SUGGESTIONS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => {
                setQuery(s)
                rag.mutate(s)
              }}
              className="rounded-full bg-[#F9FAFB] px-2.5 py-1 text-[11px] text-[#5B616E] hover:bg-[#EBF1FF] hover:text-[#0052FF]"
            >
              {s}
            </button>
          ))}
        </div>
      </Panel>

      {rag.data && (
        <Panel
          title="Answer"
          meta={
            <span className="text-[10px] text-[#9397A0]">
              conf {(rag.data.confidence * 100).toFixed(0)}% · {rag.data.mode}
            </span>
          }
          bodyClassName="space-y-3 px-3 py-2.5"
        >
          <div className="flex items-start gap-2">
            <BookOpen className="mt-0.5 h-4 w-4 shrink-0 text-[#0052FF]" />
            <p className="text-xs leading-relaxed text-[#0A0B0D]">{rag.data.answer}</p>
          </div>
          <div className="border-t border-[#EEF0F3] pt-2.5">
            <p className="mb-1.5 text-[10px] font-semibold uppercase text-[#9397A0]">Citations</p>
            <ul className="space-y-1.5">
              {rag.data.citations.map((c) => (
                <li key={`${c.source}-${c.section}`} className="text-xs text-[#5B616E]">
                  <span className="font-medium text-[#0A0B0D]">{c.source}</span>
                  <span className="text-[#9397A0]"> — {c.section}</span>
                </li>
              ))}
            </ul>
          </div>
          {!rag.data.grounded && (
            <p className="text-[11px] text-[#CF202F]">INSUFFICIENT_CONTEXT — verify with duty officer</p>
          )}
        </Panel>
      )}

      {rag.isPending && (
        <Panel bodyClassName="px-3 py-2.5">
          <p className="text-xs text-[#9397A0]">Retrieving SOP chunks…</p>
        </Panel>
      )}
    </div>
  )
}