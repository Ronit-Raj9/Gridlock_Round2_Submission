'use client'

import { cn } from '@/lib/utils'

export interface Lesson {
  domain: string
  severity: string
  finding: string
  action: string
  rank: number
}

const SEVERITY_STYLES: Record<string, { bg: string; border: string; chip: string; chipText: string; label: string }> = {
  critical: { bg: '#FFF0F0', border: '#F7CDCD', chip: '#CF202F', chipText: '#FFFFFF', label: 'CRITICAL' },
  high: { bg: '#FFF4EC', border: '#FAD9C2', chip: '#E0531F', chipText: '#FFFFFF', label: 'HIGH' },
  medium: { bg: '#FFFBEB', border: '#F5E6B8', chip: '#B7791F', chipText: '#FFFFFF', label: 'MEDIUM' },
  low: { bg: '#F9FAFB', border: '#EEF0F3', chip: '#5B616E', chipText: '#FFFFFF', label: 'LOW' },
  info: { bg: '#EBF1FF', border: '#CFDEFF', chip: '#0052FF', chipText: '#FFFFFF', label: 'INFO' },
}

export function LessonCard({ lesson }: { lesson: Lesson }) {
  const sev = lesson.severity?.toLowerCase() ?? 'low'
  const s = SEVERITY_STYLES[sev] ?? SEVERITY_STYLES.low

  return (
    <div
      className="rounded-xl border p-3"
      style={{ background: s.bg, borderColor: s.border }}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 min-w-0">
          <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-white/70 text-[10px] font-bold tabular-nums text-[#0A0B0D]">
            {lesson.rank}
          </span>
          <span className="truncate text-[10px] font-semibold uppercase tracking-wide text-[#5B616E]">
            {lesson.domain}
          </span>
        </div>
        <span
          className="shrink-0 rounded-full px-2 py-0.5 text-[9px] font-bold tracking-wide"
          style={{ background: s.chip, color: s.chipText }}
        >
          {s.label}
        </span>
      </div>
      <p className="mt-2 text-[13px] font-semibold leading-snug text-[#0A0B0D]">{lesson.finding}</p>
      <p className={cn('mt-1.5 text-[12px] leading-snug text-[#5B616E]')}>
        <span className="font-semibold text-[#0A0B0D]">Action: </span>
        {lesson.action}
      </p>
    </div>
  )
}
