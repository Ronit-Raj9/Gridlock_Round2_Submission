'use client'

import { cn } from '@/lib/utils'
import { cva, type VariantProps } from 'class-variance-authority'
import { Line, LineChart, ResponsiveContainer } from 'recharts'

const buttonVariants = cva(
  'inline-flex items-center justify-center gap-2 font-medium transition-colors duration-150 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[rgba(0,82,255,0.35)] disabled:opacity-50',
  {
    variants: {
      variant: {
        primary: 'bg-[#0052FF] text-white hover:bg-[#014CEC]',
        dark: 'bg-[#0A0B0D] text-white hover:bg-[#1A1D21]',
        secondary: 'bg-[#EEF0F3] text-[#0A0B0D] hover:bg-[#DCDFE4]',
        ghost: 'bg-transparent text-[#0A0B0D] hover:bg-[#F9FAFB]',
        outline: 'border border-[#DCDFE4] bg-white text-[#0A0B0D] hover:bg-[#F9FAFB]',
      },
      size: {
        sm: 'h-9 px-4 text-sm',
        md: 'h-11 px-5 text-sm',
        lg: 'h-12 px-6 text-base',
      },
    },
    defaultVariants: { variant: 'primary', size: 'md' },
  },
)

export function PillButton({
  className,
  variant,
  size,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof buttonVariants>) {
  return <button className={cn(buttonVariants({ variant, size }), className)} {...props} />
}

export function Card({
  className,
  children,
  dark,
}: {
  className?: string
  children: React.ReactNode
  dark?: boolean
}) {
  return (
    <div
      className={cn(
        'rounded-lg border',
        dark ? 'bg-[#0A0B0D] text-white border-[#1A1D21]' : 'bg-white border-[#EEF0F3]',
        className,
      )}
    >
      {children}
    </div>
  )
}

export function DeltaText({ value, invert, suffix = '' }: { value: number; invert?: boolean; suffix?: string }) {
  const positive = invert ? value < 0 : value > 0
  const negative = invert ? value > 0 : value < 0
  return (
    <span
      className={cn(
        'text-xs font-medium tabular-nums',
        positive && 'text-[#098551]',
        negative && 'text-[#CF202F]',
        !positive && !negative && 'text-[#9397A0]',
      )}
    >
      {value > 0 ? '+' : ''}
      {value.toFixed(1)}
      {suffix}
    </span>
  )
}

export function Sparkline({
  data,
  color = '#0052FF',
  className,
}: {
  data: number[]
  color?: string
  className?: string
}) {
  const chartData = data.map((v, i) => ({ i, v }))
  return (
    <div className={cn('h-8 w-20', className)}>
      <ResponsiveContainer width="100%" height="100%" minWidth={1} minHeight={1}>
        <LineChart data={chartData}>
          <Line type="monotone" dataKey="v" stroke={color} strokeWidth={1.5} dot={false} />
        </LineChart>
      </ResponsiveContainer>
    </div>
  )
}

export function BalanceHeader({
  label,
  value,
  unit,
  delta,
  invertDelta,
  spark,
}: {
  label: string
  value: string | number
  unit?: string
  delta?: number
  invertDelta?: boolean
  spark?: number[]
}) {
  return (
    <Card className="p-4">
      <p className="text-xs font-medium uppercase tracking-wide text-[#9397A0]">{label}</p>
      <div className="mt-2 flex items-end justify-between gap-2">
        <div>
          <p className="text-2xl font-bold tracking-tight text-[#0A0B0D] tabular-nums xl:text-3xl">
            {value}
            {unit && <span className="ml-1 text-base font-medium text-[#5B616E] xl:text-lg">{unit}</span>}
          </p>
          {delta !== undefined && (
            <div className="mt-0.5">
              <DeltaText value={delta} invert={invertDelta} />
            </div>
          )}
        </div>
        {spark && spark.length > 0 && <Sparkline data={spark} />}
      </div>
    </Card>
  )
}

export function AssetRow({
  name,
  badge,
  value,
  delta,
  spark,
  selected,
  onClick,
}: {
  name: string
  badge: string
  value: string
  delta?: string
  spark?: number[]
  selected?: boolean
  onClick?: () => void
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cn(
        'w-full flex items-center gap-3 p-3 rounded-2xl border transition-all text-left',
        selected ? 'border-[#0052FF] bg-[#EBF1FF]' : 'border-transparent hover:bg-[#F9FAFB] hover:border-[#EEF0F3]',
      )}
    >
      <div className="h-9 w-9 rounded-full bg-[#EBF1FF] flex items-center justify-center text-[#0052FF] text-xs font-bold">
        ◉
      </div>
      <div className="flex-1 min-w-0">
        <p className="font-semibold text-[#0A0B0D] truncate">{name}</p>
        <p className="text-xs text-[#9397A0]">{badge}</p>
      </div>
      {spark && <Sparkline data={spark} />}
      <div className="text-right">
        <p className="font-semibold tabular-nums text-[#0A0B0D]">{value}</p>
        {delta && <p className="text-xs text-[#9397A0]">{delta}</p>}
      </div>
    </button>
  )
}

export function TierBadge({ tier }: { tier: string }) {
  const normalized = tier === 'critical' ? 'critical' : tier === 'high' || tier === 'warning' ? 'warning' : 'watch'
  const styles = {
    watch: { bg: '#F9FAFB', color: '#5B616E', label: 'WATCH' },
    warning: { bg: '#FFF4EC', color: '#ED702F', label: 'WARNING' },
    critical: { bg: '#FFF0F0', color: '#CF202F', label: 'CRITICAL' },
  }[normalized]
  return (
    <span
      className="px-2 py-0.5 rounded-full text-[10px] font-bold tracking-wide"
      style={{ background: styles.bg, color: styles.color }}
    >
      {styles.label}
    </span>
  )
}

export function RiskBadge({ lambda }: { lambda: number }) {
  const level = lambda >= 6 ? 'CRIT' : lambda >= 4 ? 'HIGH' : lambda >= 2.5 ? 'ELEV' : 'LOW'
  const color = lambda >= 6 ? '#CF202F' : lambda >= 4 ? '#E0531F' : lambda >= 2.5 ? '#ED702F' : '#098551'
  return (
    <span className="px-2 py-0.5 rounded-full text-xs font-semibold" style={{ background: `${color}18`, color }}>
      {level}
    </span>
  )
}

export function SegmentedTabs<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { id: T; label: string }[]
  value: T
  onChange: (v: T) => void
}) {
  return (
    <div className="inline-flex p-1 bg-[#F9FAFB] rounded-full border border-[#EEF0F3]">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          onClick={() => onChange(o.id)}
          className={cn(
            'px-4 py-1.5 rounded-full text-sm font-medium transition-all',
            value === o.id ? 'bg-white text-[#0052FF] shadow-sm' : 'text-[#5B616E]',
          )}
        >
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function PageHeader({ title, subtitle, actions }: { title: string; subtitle?: string; actions?: React.ReactNode }) {
  return (
    <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 mb-6">
      <div>
        <h1 className="text-4xl font-bold tracking-tight text-[#0A0B0D] text-balance">{title}</h1>
        {subtitle && <p className="text-[#5B616E] mt-1">{subtitle}</p>}
      </div>
      {actions}
    </div>
  )
}

export function EmptyState({ title, description }: { title: string; description?: string }) {
  return (
    <div className="flex flex-col items-center justify-center py-16 text-center">
      <p className="font-semibold text-[#0A0B0D]">{title}</p>
      {description && <p className="text-sm text-[#9397A0] mt-1 max-w-sm">{description}</p>}
    </div>
  )
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn('animate-pulse rounded-xl bg-[#EEF0F3]', className)} />
}