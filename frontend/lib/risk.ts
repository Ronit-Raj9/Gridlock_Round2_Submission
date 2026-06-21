export type RiskLevel = 'very-low' | 'low' | 'moderate' | 'high' | 'very-high'

export function riskLevel(lambda: number): RiskLevel {
  if (lambda >= 6) return 'very-high'
  if (lambda >= 4) return 'high'
  if (lambda >= 2.5) return 'moderate'
  if (lambda >= 1.5) return 'low'
  return 'very-low'
}

export function riskColor(lambda: number): string {
  const level = riskLevel(lambda)
  const map: Record<RiskLevel, string> = {
    'very-low': '#098551',
    low: '#7CA80F',
    moderate: '#ED702F',
    high: '#E0531F',
    'very-high': '#CF202F',
  }
  return map[level]
}

export function riskLabel(lambda: number): string {
  const level = riskLevel(lambda)
  const map: Record<RiskLevel, string> = {
    'very-low': 'LOW',
    low: 'LOW',
    moderate: 'ELEV',
    high: 'HIGH',
    'very-high': 'CRIT',
  }
  return map[level]
}

export function riskRgb(lambda: number, alpha = 220): [number, number, number, number] {
  const hex = riskColor(lambda)
  const r = parseInt(hex.slice(1, 3), 16)
  const g = parseInt(hex.slice(3, 5), 16)
  const b = parseInt(hex.slice(5, 7), 16)
  return [r, g, b, alpha]
}

export function tierColor(tier: string): string {
  if (tier === 'critical') return '#CF202F'
  if (tier === 'high') return '#ED702F'
  return '#0052FF'
}