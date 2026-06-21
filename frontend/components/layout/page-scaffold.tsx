'use client'

import { cn } from '@/lib/utils'

interface PageScaffoldProps {
  title: string
  subtitle?: string
  meta?: React.ReactNode
  actions?: React.ReactNode
  children: React.ReactNode
  fill?: boolean
  className?: string
}

/** Command Center–style page shell: compact header + flex-fill body. */
export function PageScaffold({
  title,
  subtitle,
  meta,
  actions,
  children,
  fill = true,
  className,
}: PageScaffoldProps) {
  return (
    <div
      className={cn(
        'flex flex-col gap-2 overflow-hidden p-3 lg:gap-2.5 lg:p-4',
        fill && 'h-full min-h-0',
        className,
      )}
    >
      <header className="flex shrink-0 items-center justify-between gap-3">
        <div className="min-w-0">
          <h1 className="text-base font-bold tracking-tight text-[#0A0B0D] lg:text-lg">{title}</h1>
          {subtitle && <p className="truncate text-[11px] text-[#9397A0]">{subtitle}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-2">
          {meta}
          {actions}
        </div>
      </header>
      <div className={cn(fill && 'min-h-0 flex-1')}>{children}</div>
    </div>
  )
}

/** White panel with optional header strip. */
export function Panel({
  title,
  meta,
  children,
  className,
  bodyClassName,
}: {
  title?: string
  meta?: React.ReactNode
  children: React.ReactNode
  className?: string
  bodyClassName?: string
}) {
  return (
    <section
      className={cn(
        'flex min-h-0 flex-col overflow-hidden rounded-xl border border-[#EEF0F3] bg-white shadow-[0_1px_2px_rgba(10,11,13,0.04)]',
        className,
      )}
    >
      {(title || meta) && (
        <div className="flex shrink-0 items-center justify-between border-b border-[#EEF0F3] px-3 py-2">
          {title && <p className="text-xs font-semibold text-[#0A0B0D]">{title}</p>}
          {meta}
        </div>
      )}
      <div className={cn('min-h-0 flex-1', bodyClassName)}>{children}</div>
    </section>
  )
}