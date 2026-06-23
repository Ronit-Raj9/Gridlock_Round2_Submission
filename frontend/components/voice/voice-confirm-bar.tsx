'use client'

import { useEffect, useId, useRef } from 'react'
import { Check } from 'lucide-react'

import { cn } from '@/lib/utils'

export type VoiceConfirmBarProps = {
  pending: boolean
  prompt: string | null
  onConfirm: () => void | Promise<void>
  onCancel: () => void | Promise<void>
  busy: boolean
  size?: 'sm' | 'md'
}

export function VoiceConfirmBar({
  pending,
  prompt,
  onConfirm,
  onCancel,
  busy,
  size = 'md',
}: VoiceConfirmBarProps) {
  const titleId = useId()
  const confirmRef = useRef<HTMLButtonElement>(null)
  const sm = size === 'sm'

  useEffect(() => {
    if (prompt) {
      confirmRef.current?.focus()
    }
  }, [prompt])

  useEffect(() => {
    if (!prompt) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !busy) {
        e.preventDefault()
        void onCancel()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [prompt, busy, onCancel])

  if (!prompt) return null

  return (
    <div
      role="alertdialog"
      aria-modal="true"
      aria-labelledby={titleId}
      className={cn(
        'rounded-xl border border-[#ED702F]/30 bg-[#ED702F]/10',
        sm ? 'px-2.5 py-2' : 'px-3 py-2.5',
      )}
    >
      <div className="flex items-start gap-2">
        <Check
          className={cn('shrink-0 text-[#ED702F]', sm ? 'mt-0.5 h-3.5 w-3.5' : 'mt-0.5 h-4 w-4')}
        />
        <p
          id={titleId}
          className={cn('flex-1 leading-snug text-[#5B616E]', sm ? 'text-[11px]' : 'text-sm')}
        >
          {prompt}
        </p>
      </div>
      <div className={cn('flex gap-2', sm ? 'mt-2' : 'mt-2')}>
        <button
          ref={confirmRef}
          type="button"
          disabled={!pending || busy}
          onClick={() => void onConfirm()}
          className={cn(
            'flex-1 rounded-lg bg-[#ED702F] font-semibold text-white hover:bg-[#d96528] disabled:opacity-50',
            sm ? 'px-2 py-1.5 text-[11px]' : 'px-3 py-2 text-sm',
          )}
        >
          Confirm
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void onCancel()}
          className={cn(
            'flex-1 rounded-lg border border-[#EEF0F3] bg-white font-semibold text-[#5B616E] hover:bg-[#F9FAFB] disabled:opacity-50',
            sm ? 'px-2 py-1.5 text-[11px]' : 'px-3 py-2 text-sm',
          )}
        >
          Cancel
        </button>
      </div>
      <p className={cn('text-[#9397A0]', sm ? 'mt-1.5 text-[10px]' : 'mt-1.5 text-[11px]')}>
        Or say “confirm” to proceed
      </p>
    </div>
  )
}
