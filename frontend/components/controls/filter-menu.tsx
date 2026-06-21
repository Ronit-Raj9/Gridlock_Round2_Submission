'use client'

import { useEffect, useId, useRef, useState } from 'react'
import { Check, ChevronDown } from 'lucide-react'
import { cn } from '@/lib/utils'

export interface FilterOption {
  value: string
  label: string
  hint?: string
  count?: number
}

interface FilterMenuProps {
  options: FilterOption[]
  value: string
  onChange: (value: string) => void
  label?: string
  disabled?: boolean
  className?: string
}

export function FilterMenu({
  options,
  value,
  onChange,
  label = 'Filter',
  disabled,
  className,
}: FilterMenuProps) {
  const [open, setOpen] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const listId = useId()
  const selected = options.find((o) => o.value === value)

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

  return (
    <div ref={rootRef} className={cn('relative', className)}>
      <button
        type="button"
        disabled={disabled}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((v) => !v)}
        className={cn(
          'flex h-9 w-full items-center justify-between gap-2 rounded-md border border-[#EEF0F3] bg-white px-3 text-left text-sm transition-colors',
          'hover:border-[#DCDFE4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(0,82,255,0.35)]',
          open && 'border-[#0052FF] ring-2 ring-[rgba(0,82,255,0.15)]',
          disabled && 'cursor-not-allowed opacity-50',
        )}
      >
        <span className="truncate text-[#0A0B0D]">
          {selected?.label ?? label}
          {selected?.count != null && (
            <span className="ml-1.5 font-mono text-xs text-[#9397A0]">{selected.count}</span>
          )}
        </span>
        <ChevronDown
          className={cn('h-4 w-4 shrink-0 text-[#9397A0] transition-transform', open && 'rotate-180')}
        />
      </button>

      {open && (
        <ul
          id={listId}
          role="listbox"
          aria-label={label}
          className="absolute left-0 right-0 top-[calc(100%+4px)] z-50 overflow-hidden rounded-md border border-[#EEF0F3] bg-white py-1 shadow-[0_4px_16px_rgba(10,11,13,0.08)]"
        >
          {options.map((option) => {
            const isSelected = option.value === value
            return (
              <li key={option.value} role="presentation">
                <button
                  type="button"
                  role="option"
                  aria-selected={isSelected}
                  onClick={() => {
                    onChange(option.value)
                    setOpen(false)
                  }}
                  className={cn(
                    'flex w-full items-center gap-2 px-3 py-2 text-left text-sm transition-colors',
                    isSelected ? 'bg-[#EBF1FF] text-[#0052FF]' : 'text-[#0A0B0D] hover:bg-[#F9FAFB]',
                  )}
                >
                  <span className="flex-1">{option.label}</span>
                  {option.count != null && (
                    <span className="font-mono text-xs text-[#9397A0]">{option.count}</span>
                  )}
                  {isSelected && <Check className="h-3.5 w-3.5 shrink-0" />}
                </button>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
