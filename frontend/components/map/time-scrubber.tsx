'use client'

import { Pause, Play, RotateCcw } from 'lucide-react'
import type { ReplaySpeed } from '@/hooks/use-replay-clock'
import type { ReplaySpan } from '@/lib/replay'
import { clockLabel } from '@/lib/replay'
import { cn } from '@/lib/utils'

interface TimeScrubberProps {
  /** Current clock position, epoch ms. */
  t: number
  span: ReplaySpan
  playing: boolean
  speed: ReplaySpeed
  ended?: boolean
  reducedMotion?: boolean
  onToggle: () => void
  onSeek: (t: number) => void
  onSpeed: (s: ReplaySpeed) => void
  onRestart?: () => void
  variant?: 'bar' | 'floating'
  compact?: boolean
  className?: string
}

const SPEEDS: ReplaySpeed[] = [1, 4, 16]

/**
 * The day clock — drives an accelerated replay of REAL ASTraM events. Play /
 * pause, speed (1× / 4× / 16×), draggable scrub, honest HH:MM, LIVE while
 * playing. Controlled: the page owns the clock via useReplayClock.
 */
export function TimeScrubber({
  t,
  span,
  playing,
  speed,
  ended = false,
  reducedMotion = false,
  onToggle,
  onSeek,
  onSpeed,
  onRestart,
  variant = 'bar',
  compact = false,
  className,
}: TimeScrubberProps) {
  const floating = variant === 'floating'
  const slim = compact || floating
  const showRestart = ended && onRestart

  return (
    <div
      className={cn(
        'flex flex-col gap-1',
        slim ? 'rounded-lg px-2 py-1.5' : 'rounded-2xl px-3 py-2',
        floating
          ? 'border border-[#EEF0F3] bg-white/95 shadow-[0_2px_8px_rgba(10,11,13,0.06)] backdrop-blur-sm'
          : 'border border-[#EEF0F3] bg-white',
        className,
      )}
    >
      <div className="flex items-center gap-1.5">
        <button
          type="button"
          onClick={showRestart ? onRestart : onToggle}
          aria-label={showRestart ? 'Restart replay' : playing ? 'Pause replay' : 'Play replay'}
          className={cn(
            'flex shrink-0 items-center justify-center rounded-full transition-colors',
            slim ? 'h-6 w-6' : 'h-8 w-8',
            playing
              ? 'bg-[#0052FF] text-white hover:bg-[#014CEC]'
              : 'bg-[#EBF1FF] text-[#0052FF] hover:bg-[#D6E4FF]',
          )}
        >
          {showRestart ? (
            <RotateCcw className={slim ? 'h-3 w-3' : 'h-3.5 w-3.5'} />
          ) : playing ? (
            <Pause className={slim ? 'h-3 w-3' : 'h-3.5 w-3.5'} />
          ) : (
            <Play className={cn(slim ? 'h-3 w-3' : 'h-3.5 w-3.5', 'ml-0.5')} />
          )}
        </button>

        <input
          type="range"
          min={span.start}
          max={span.end}
          step={1000}
          value={Math.min(span.end, Math.max(span.start, t))}
          onChange={(e) => onSeek(Number(e.target.value))}
          className={cn('min-w-0 flex-1 accent-[#0052FF]', slim ? 'h-1' : '')}
          aria-label="Replay clock"
        />

        <span
          className={cn(
            'shrink-0 text-right font-mono font-semibold tabular-nums text-[#0A0B0D]',
            slim ? 'w-10 text-[11px]' : 'w-12 text-sm',
          )}
        >
          {clockLabel(t)}
        </span>

        {playing && (
          <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-[#FFF0F0] px-1.5 py-0.5 text-[9px] font-bold uppercase tracking-wide text-[#CF202F]">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#CF202F]" />
            Live
          </span>
        )}

        <div className="flex shrink-0 items-center gap-0.5">
          {SPEEDS.map((s) => (
            <button
              key={s}
              type="button"
              onClick={() => onSpeed(s)}
              aria-pressed={speed === s}
              className={cn(
                'rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums transition-colors',
                speed === s
                  ? 'bg-[#0052FF] text-white'
                  : 'bg-[#F1F3F5] text-[#5B616E] hover:bg-[#E6E9ED]',
              )}
            >
              {s}×
            </button>
          ))}
        </div>
      </div>

      <p className="px-0.5 text-[9px] leading-tight text-[#9397A0]">
        Replay — real ASTraM events (accelerated)
        {reducedMotion && ' · reduced-motion: scrub manually'}
      </p>
    </div>
  )
}
