'use client'

import { useCallback, useEffect, useRef, useState } from 'react'
import { usePathname } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { toast } from 'sonner'
import { Send, Sparkles } from 'lucide-react'
import { api } from '@/lib/api/client'
import { parseApiErrorMessage } from '@/lib/api/parse-error'
import { useShiftContext } from '@/hooks/use-shift-context'
import { getUiSnapshot } from '@/hooks/use-voice-context'
import { useUiStore } from '@/stores/ui-store'
import { PillButton } from '@/components/coinbase/primitives'
import { PageScaffold, Panel } from '@/components/layout/page-scaffold'
import { ChatMessage, type CopilotChatMsg } from '@/components/copilot/chat-message'
import { RiskHeatmapPanel, RiskHeatmapToggle } from '@/components/copilot/risk-heatmap-panel'
import { cn } from '@/lib/utils'
import { consumeSse } from '@/lib/sse-client'

const PROMPTS = [
  'Where should I deploy 16 units for S2 tonight?',
  'Why is Silk Board high risk?',
  'Plan a diversion if KR Puram closes.',
  'Generate the shift briefing.',
]

async function streamChat(
  messages: { role: string; content: string }[],
  date: string,
  shift: number,
  uiSnapshot: ReturnType<typeof getUiSnapshot>,
  onToken: (tok: string) => void,
  onMeta: (meta: {
    mode?: string
    tool_runs?: string[]
    sources?: Record<string, unknown>[]
    grounded?: boolean
    retrieval_hits?: number
  }) => void,
): Promise<void> {
  const res = await fetch('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ messages, date, shift, ui_snapshot: uiSnapshot }),
  })

  if (!res.ok || !res.body) {
    const fallback = await api.chat({
      messages: messages as { role: 'user' | 'assistant' | 'system'; content: string }[],
      date,
      shift: shift as 1 | 2 | 3,
      ui_snapshot: uiSnapshot,
    })
    onMeta({
      mode: fallback.mode,
      tool_runs: fallback.tool_runs,
      sources: fallback.sources,
      grounded: fallback.grounded,
      retrieval_hits: fallback.retrieval_hits,
    })
    onToken(fallback.text)
    return
  }

  let sawToken = false

  await consumeSse(res.body, (ev) => {
    if (ev.event === 'meta' && ev.data) {
      try {
        onMeta(JSON.parse(ev.data))
      } catch {
        /* ignore malformed meta */
      }
      return
    }
    if (ev.event === 'token' && ev.data) {
      sawToken = true
      onToken(ev.data)
    }
  })

  if (!sawToken) {
    const fallback = await api.chat({
      messages: messages as { role: 'user' | 'assistant' | 'system'; content: string }[],
      date,
      shift: shift as 1 | 2 | 3,
      ui_snapshot: uiSnapshot,
    })
    onMeta({
      mode: fallback.mode,
      tool_runs: fallback.tool_runs,
      sources: fallback.sources,
      grounded: fallback.grounded,
      retrieval_hits: fallback.retrieval_hits,
    })
    onToken(fallback.text)
  }
}

export default function CopilotPage() {
  const pathname = usePathname()
  const { date, shift } = useShiftContext()
  const [messages, setMessages] = useState<CopilotChatMsg[]>([])
  const [input, setInput] = useState('')
  const [streaming, setStreaming] = useState(false)
  const [showHeatmap, setShowHeatmap] = useState(true)
  const scrollRef = useRef<HTMLDivElement>(null)

  const { data: chatStatus } = useQuery({
    queryKey: ['chat-status'],
    queryFn: api.chatStatus,
    staleTime: 60_000,
  })

  const setDrawer = useUiStore((s) => s.setDrawer)
  const drawer = useUiStore((s) => s.drawer)
  const drawerOpen = useUiStore((s) => s.drawerOpen)

  useEffect(() => {
    if (drawerOpen && drawer === 'actions') {
      setDrawer(null, false)
    }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps -- once on mount

  const llmReady = chatStatus?.ready ?? false
  const llmLabel = llmReady
    ? `LiteLLM · ${chatStatus?.model ?? 'gpt-4o-mini'}`
    : chatStatus?.enabled
      ? 'LLM enabled — API key missing'
      : 'Template mode — set PRAHARI_ENABLE_LLM=true'

  const scrollToBottom = useCallback(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: 'smooth' })
  }, [])

  const send = useCallback(
    async (text: string) => {
      if (!text.trim() || streaming) return

      const history = [...messages, { role: 'user' as const, text: text.trim() }]
      setMessages([...history, { role: 'assistant', text: '' }])
      setInput('')
      setStreaming(true)

      let assistantText = ''
      let meta: {
        mode?: string
        tool_runs?: string[]
        sources?: Record<string, unknown>[]
        grounded?: boolean
        retrieval_hits?: number
      } = {}

      try {
        await streamChat(
          history.map((h) => ({ role: h.role, content: h.text })),
          date,
          shift,
          getUiSnapshot(pathname),
          (tok) => {
            assistantText += tok
            setMessages((m) => {
              const copy = [...m]
              copy[copy.length - 1] = {
                role: 'assistant',
                text: assistantText,
                mode: meta.mode,
                sources: meta.sources,
                toolRuns: meta.tool_runs,
                grounded: meta.grounded,
                retrievalHits: meta.retrieval_hits,
              }
              return copy
            })
            scrollToBottom()
          },
          (m) => {
            meta = m
          },
        )
      } catch (err) {
        toast.error(parseApiErrorMessage(err instanceof Error ? err.message : 'Chat failed'))
        setMessages((m) => m.slice(0, -1))
      } finally {
        setStreaming(false)
      }
    },
    [date, messages, pathname, scrollToBottom, shift, streaming],
  )

  return (
    <PageScaffold
      title="AI Copilot"
      subtitle="Grounded chat with ops context, SOP retrieval, and LiteLLM"
      meta={
        <span
          className={cn(
            'rounded-full px-2 py-0.5 text-[10px] font-semibold',
            llmReady ? 'bg-[#09855118] text-[#098551]' : 'bg-[#ED702F18] text-[#ED702F]',
          )}
        >
          {llmLabel}
        </span>
      }
      actions={<RiskHeatmapToggle open={showHeatmap} onToggle={() => setShowHeatmap((v) => !v)} />}
    >
      <div
        className={cn(
          'grid h-full min-h-0 gap-2.5',
          showHeatmap ? 'grid-cols-1 lg:grid-cols-[minmax(0,1fr)_minmax(280px,340px)]' : 'grid-cols-1',
        )}
      >
        <Panel
          title="Chat"
          className="h-full min-h-0"
          meta={
            <span className="font-mono text-[10px] tabular-nums text-[#9397A0]">
              {date} · S{shift}
            </span>
          }
          bodyClassName="flex min-h-0 flex-col p-0"
        >
          {messages.length === 0 && (
            <div className="shrink-0 border-b border-[#EEF0F3] bg-[#FAFBFC] px-4 py-4">
              <div className="mx-auto max-w-xl text-center">
                <div className="mx-auto mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-[#EBF1FF] text-[#0052FF]">
                  <Sparkles className="h-5 w-5" />
                </div>
                <p className="text-sm font-semibold text-[#0A0B0D]">Ask Praharī anything</p>
                <p className="mt-1 text-[11px] leading-relaxed text-[#9397A0]">
                  Forecast hotspots, unit placement, diversions, and shift briefings — grounded to
                  live ops context and SOPs.
                </p>
              </div>
              <div className="mx-auto mt-4 grid max-w-2xl gap-2 sm:grid-cols-2">
                {PROMPTS.map((p) => (
                  <button
                    key={p}
                    type="button"
                    onClick={() => send(p)}
                    disabled={streaming}
                    className="rounded-xl border border-[#EEF0F3] bg-white px-3 py-2.5 text-left text-[11px] font-medium leading-snug text-[#5B616E] transition-all hover:border-[#0052FF]/30 hover:bg-[#EBF1FF]/40 hover:text-[#0052FF] disabled:opacity-50"
                  >
                    {p}
                  </button>
                ))}
              </div>
            </div>
          )}

          <div
            ref={scrollRef}
            className="min-h-0 flex-1 space-y-4 overflow-y-auto bg-[#FAFBFC] px-4 py-4"
          >
            {messages.map((m, i) => (
              <ChatMessage
                key={i}
                message={m}
                streaming={streaming}
                isLast={i === messages.length - 1}
              />
            ))}
          </div>

          <div className="shrink-0 border-t border-[#EEF0F3] bg-white px-4 py-3">
            <div className="flex items-end gap-2">
              <textarea
                value={input}
                onChange={(e) => setInput(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && !e.shiftKey) {
                    e.preventDefault()
                    send(input)
                  }
                }}
                placeholder="Ask Praharī…"
                rows={1}
                className="max-h-28 min-h-[40px] flex-1 resize-none rounded-xl border border-[#EEF0F3] bg-[#FAFBFC] px-3.5 py-2.5 text-[13px] leading-relaxed text-[#0A0B0D] outline-none transition-colors placeholder:text-[#9397A0] focus:border-[#0052FF] focus:bg-white focus:ring-2 focus:ring-[#0052FF]/10"
                disabled={streaming}
              />
              <PillButton
                size="sm"
                className="h-10 shrink-0 px-3.5"
                onClick={() => send(input)}
                disabled={streaming || !input.trim()}
                aria-label="Send message"
              >
                {streaming ? (
                  <span className="text-xs">…</span>
                ) : (
                  <Send className="h-4 w-4" />
                )}
              </PillButton>
            </div>
            <p className="mt-1.5 text-[10px] text-[#9397A0]">
              Enter to send · Shift+Enter for new line · Voice mic bottom-right
            </p>
          </div>
        </Panel>

        {showHeatmap && <RiskHeatmapPanel />}
      </div>
    </PageScaffold>
  )
}