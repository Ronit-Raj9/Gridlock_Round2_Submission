'use client'

import { Sparkles } from 'lucide-react'
import { cn } from '@/lib/utils'
import { MarkdownContent } from './markdown-content'

export type CopilotChatMsg = {
  role: 'user' | 'assistant'
  text: string
  mode?: string
  grounded?: boolean
  sources?: Record<string, unknown>[]
  toolRuns?: string[]
  retrievalHits?: number
}

function sourceLabel(src: Record<string, unknown>): string {
  const kind = String(src.kind ?? src.type ?? 'source')
  const title = src.title ?? src.corridor_name ?? src.doc_id
  return title ? `${kind}: ${title}` : kind
}

export function ChatMessage({
  message,
  streaming = false,
  isLast = false,
}: {
  message: CopilotChatMsg
  streaming?: boolean
  isLast?: boolean
}) {
  const isUser = message.role === 'user'
  const showMeta =
    !isUser &&
    !(streaming && isLast) &&
    Boolean(message.toolRuns?.length || message.sources?.length || message.mode)

  if (isUser) {
    return (
      <div className="flex justify-end">
        <div className="max-w-[min(85%,520px)] rounded-2xl rounded-br-md bg-[#0052FF] px-3.5 py-2.5 shadow-sm">
          <p className="text-[13px] leading-relaxed text-white">{message.text}</p>
        </div>
      </div>
    )
  }

  return (
    <div className="flex gap-2.5">
      <div
        className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-[#EBF1FF] text-[#0052FF]"
        aria-hidden
      >
        <Sparkles className="h-3.5 w-3.5" />
      </div>

      <div className="min-w-0 max-w-[min(92%,640px)] flex-1">
        <div
          className={cn(
            'rounded-2xl rounded-bl-md border border-[#EEF0F3] bg-white px-3.5 py-3 shadow-[0_1px_3px_rgba(10,11,13,0.04)]',
            streaming && isLast && 'ring-1 ring-[#0052FF]/10',
          )}
        >
          {message.text ? (
            <MarkdownContent text={message.text} streaming={streaming && isLast} />
          ) : streaming && isLast ? (
            <div className="flex items-center gap-1.5 py-1">
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#0052FF] [animation-delay:-0.2s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#0052FF] [animation-delay:-0.1s]" />
              <span className="h-1.5 w-1.5 animate-bounce rounded-full bg-[#0052FF]" />
            </div>
          ) : null}
        </div>

        {showMeta && (
          <div className="mt-2 space-y-1.5 px-1">
            <p className="text-[10px] font-medium text-[#9397A0]">
              {message.mode ?? 'template'}
              {message.grounded === false ? ' · ungrounded' : ' · grounded'}
              {message.retrievalHits != null && message.retrievalHits > 0
                ? ` · ${message.retrievalHits} SOP hits`
                : ''}
            </p>
            {message.toolRuns && message.toolRuns.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {message.toolRuns.map((tool) => (
                  <span
                    key={tool}
                    className="rounded-full border border-[#0052FF]/15 bg-[#EBF1FF]/60 px-2 py-0.5 text-[9px] font-semibold text-[#0052FF]"
                  >
                    {tool}
                  </span>
                ))}
              </div>
            )}
            {message.sources && message.sources.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {message.sources.slice(0, 6).map((src, j) => (
                  <span
                    key={j}
                    className="rounded-full border border-[#EEF0F3] bg-[#F9FAFB] px-2 py-0.5 text-[9px] text-[#5B616E]"
                  >
                    {sourceLabel(src)}
                  </span>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}