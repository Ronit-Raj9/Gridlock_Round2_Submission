import { TrendingDown, TrendingUp, Minus } from 'lucide-react'

interface MetricCardProps {
  label: string
  value: string | number
  unit?: string
  change?: number
  trend?: 'up' | 'down' | 'stable'
  icon?: React.ReactNode
  className?: string
}

export function MetricCard({
  label,
  value,
  unit,
  change,
  trend = 'stable',
  icon,
  className = '',
}: MetricCardProps) {
  const getTrendColor = () => {
    if (trend === 'up') return 'text-destructive'
    if (trend === 'down') return 'text-accent'
    return 'text-muted-foreground'
  }

  const getTrendIcon = () => {
    if (trend === 'up') return <TrendingUp size={16} />
    if (trend === 'down') return <TrendingDown size={16} />
    return <Minus size={16} />
  }

  return (
    <div className={`bg-card border border-border rounded-[20px] p-6 hover:shadow-md transition-shadow ${className}`}>
      <div className="flex items-start justify-between">
        <div className="flex-1">
          <p className="text-xs font-semibold text-muted-foreground uppercase tracking-wide">{label}</p>
          <div className="mt-3 flex items-baseline gap-2">
            <span className="text-4xl font-bold text-foreground">{value}</span>
            {unit && <span className="text-sm font-medium text-muted-foreground">{unit}</span>}
          </div>
          {change !== undefined && (
            <div className={`mt-3 flex items-center gap-1 text-xs font-semibold ${getTrendColor()}`}>
              {getTrendIcon()}
              <span>
                {change > 0 ? '+' : ''}
                {change}%
              </span>
            </div>
          )}
        </div>
        {icon && <div className="text-primary/40">{icon}</div>}
      </div>
    </div>
  )
}
