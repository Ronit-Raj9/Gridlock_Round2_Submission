'use client'

import { useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'
import { corridorName } from '@/lib/corridor-helpers'
import type { Corridor } from '@/types/api'

export interface ScenarioOption {
  id: string
  label: string
  corridor: number
  magnitude: number
}

interface ScenarioPickerProps {
  options: readonly ScenarioOption[]
  value: string
  onChange: (id: string) => void
  corridors?: Corridor[]
  disabled?: boolean
  className?: string
}

export function ScenarioPicker({
  options,
  value,
  onChange,
  corridors = [],
  disabled,
  className,
}: ScenarioPickerProps) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const listRef = useRef<HTMLUListElement>(null)
  const listId = useId()

  const selected = options.find((o) => o.id === value)

  useEffect(() => {
    if (!open) return
    function onPointerDown(e: MouseEvent) {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('mousedown', onPointerDown)
    document.addEventListener('keydown', onKeyDown)
    return () => {
      document.removeEventListener('mousedown', onPointerDown)
      document.removeEventListener('keydown', onKeyDown)
    }
  }, [open])

  useEffect(() => {
    if (!open) return
    const active = listRef.current?.querySelector<HTMLElement>('[data-active="true"]')
    active?.scrollIntoView({ block: 'nearest' })
  }, [open])

  return (
    <div ref={rootRef} className={cn('relative min-w-[200px]', className)}>
      <button
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((v) => !v)}
        className={cn(
          'flex h-7 w-full items-center justify-between gap-2 rounded-md border border-[#EEF0F3] bg-[#F9FAFB] px-2.5 text-left text-xs transition-colors',
          'hover:border-[#DCDFE4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(0,82,255,0.35)]',
          open && 'border-[#0052FF] ring-2 ring-[rgba(0,82,255,0.15)]',
          disabled && 'cursor-not-allowed opacity-50',
        )}
      >
        <span className={cn('truncate', selected ? 'text-[#0A0B0D]' : 'text-[#9397A0]')}>
          {selected?.label ?? 'Choose scenario'}
        </span>
        <ChevronDown
          className={cn('h-4 w-4 shrink-0 text-[#9397A0] transition-transform', open && 'rotate-180')}
        />
      </button>

      {open && (
        <ul
          ref={listRef}
          id={listId}
          role="listbox"
          aria-label="Scenario options"
          className="absolute left-0 right-0 top-[calc(100%+4px)] z-50 overflow-hidden rounded-md border border-[#EEF0F3] bg-white py-1 shadow-[0_4px_16px_rgba(10,11,13,0.08)]"
        >
          {options.map((option) => {
            const isSelected = option.id === value
            const location = corridorName(corridors, option.corridor)
            return (
              <li key={option.id} role="presentation">
                <button
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  data-active={isSelected ? 'true' : undefined}
                  onClick={() => {
                    onChange(option.id)
                    setOpen(false)
                  }}
                  className={cn(
                    'flex w-full items-start gap-2.5 px-3 py-2 text-left transition-colors',
                    isSelected ? 'bg-[#EBF1FF]' : 'hover:bg-[#F9FAFB]',
                  )}
                >
                  <span className="min-w-0 flex-1">
                    <span className="block text-sm font-medium text-[#0A0B0D]">{option.label}</span>
                    <span className="mt-0.5 block text-xs text-[#9397A0]">
                      {location} · magnitude {option.magnitude}×
                    </span>
                  </span>
                  {isSelected && <Check className="mt-0.5 h-4 w-4 shrink-0 text-[#0052FF]" />}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
