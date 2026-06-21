'use client'

import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { cn } from '@/lib/utils'

const BASIS_RE = /Basis:\s*LEARNED forecast/i

/** Normalize common LLM spacing glitches around the honesty footer. */
export function normalizeCopilotText(text: string): string {
  return text
    .replace(/Basis:\s*LEARNEDforecast/gi, 'Basis: LEARNED forecast')
    .replace(/PRESCRIBEDoptimization/gi, 'PRESCRIBED optimization')
    .replace(/notacommand/gi, 'not a command')
    .replace(/aremodeled/gi, 'are modeled')
    .replace(/,\s*not\s*measured/gi, ', not measured')
}

export function splitMessageBody(text: string): { body: string; basis: string | null } {
  const normalized = normalizeCopilotText(text)
  const match = BASIS_RE.exec(normalized)
  if (!match) return { body: normalized.trim(), basis: null }
  const idx = match.index
  return {
    body: normalized.slice(0, idx).trimEnd(),
    basis: normalized.slice(idx).trim(),
  }
}

export function MarkdownContent({
  text,
  className,
  streaming = false,
}: {
  text: string
  className?: string
  streaming?: boolean
}) {
  const { body, basis } = splitMessageBody(text)

  return (
    <div className={cn('copilot-md', className)}>
      {streaming ? (
        <p className="whitespace-pre-wrap text-[13px] leading-[1.65] text-[#0A0B0D]">
          {body}
          <span className="ml-0.5 inline-block h-[1.1em] w-[2px] animate-pulse bg-[#0052FF]" />
        </p>
      ) : (
        <ReactMarkdown
          remarkPlugins={[remarkGfm]}
          components={{
            p: ({ children }) => (
              <p className="mb-2.5 last:mb-0 text-[13px] leading-[1.65] text-[#0A0B0D]">{children}</p>
            ),
            strong: ({ children }) => (
              <strong className="font-semibold text-[#0A0B0D]">{children}</strong>
            ),
            em: ({ children }) => <em className="italic text-[#5B616E]">{children}</em>,
            ul: ({ children }) => (
              <ul className="mb-2.5 ml-4 list-disc space-y-1 text-[13px] leading-[1.6] text-[#0A0B0D]">
                {children}
              </ul>
            ),
            ol: ({ children }) => (
              <ol className="mb-2.5 ml-4 list-decimal space-y-1 text-[13px] leading-[1.6] text-[#0A0B0D]">
                {children}
              </ol>
            ),
            li: ({ children }) => <li className="pl-0.5">{children}</li>,
            h1: ({ children }) => (
              <h3 className="mb-2 mt-3 text-sm font-bold text-[#0A0B0D] first:mt-0">{children}</h3>
            ),
            h2: ({ children }) => (
              <h4 className="mb-1.5 mt-2.5 text-[13px] font-bold text-[#0A0B0D] first:mt-0">{children}</h4>
            ),
            h3: ({ children }) => (
              <h5 className="mb-1 mt-2 text-[13px] font-semibold text-[#0A0B0D] first:mt-0">{children}</h5>
            ),
            code: ({ children, className: codeClass }) => {
              const inline = !codeClass
              return inline ? (
                <code className="rounded bg-[#EBF1FF] px-1 py-0.5 font-mono text-[11px] text-[#0052FF]">
                  {children}
                </code>
              ) : (
                <code className="block overflow-x-auto rounded-lg bg-[#F3F4F6] p-2.5 font-mono text-[11px] leading-relaxed text-[#0A0B0D]">
                  {children}
                </code>
              )
            },
            pre: ({ children }) => (
              <pre className="mb-2.5 overflow-x-auto rounded-lg bg-[#F3F4F6] p-2.5">{children}</pre>
            ),
            blockquote: ({ children }) => (
              <blockquote className="mb-2.5 border-l-2 border-[#0052FF]/30 pl-3 text-[13px] italic text-[#5B616E]">
                {children}
              </blockquote>
            ),
            a: ({ href, children }) => (
              <a
                href={href}
                className="font-medium text-[#0052FF] underline-offset-2 hover:underline"
                target="_blank"
                rel="noopener noreferrer"
              >
                {children}
              </a>
            ),
            hr: () => <hr className="my-3 border-[#EEF0F3]" />,
            table: ({ children }) => (
              <div className="mb-2.5 overflow-x-auto rounded-lg border border-[#EEF0F3]">
                <table className="w-full text-left text-[12px]">{children}</table>
              </div>
            ),
            th: ({ children }) => (
              <th className="border-b border-[#EEF0F3] bg-[#F9FAFB] px-2.5 py-1.5 font-semibold text-[#5B616E]">
                {children}
              </th>
            ),
            td: ({ children }) => (
              <td className="border-b border-[#EEF0F3] px-2.5 py-1.5 text-[#0A0B0D]">{children}</td>
            ),
          }}
        >
          {body}
        </ReactMarkdown>
      )}

      {basis && !streaming && (
        <p className="mt-3 rounded-lg border border-[#EEF0F3] bg-[#F9FAFB] px-2.5 py-2 text-[10px] leading-relaxed text-[#9397A0]">
          {basis}
        </p>
      )}
    </div>
  )
}