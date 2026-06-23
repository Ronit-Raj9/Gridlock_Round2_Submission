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

/**
 * PURPLE ramp for ML severity_index (0..1) — deliberately distinct from the
 * blue/red risk ramp so a severity overlay never reads as risk. Light lavender
 * (low) → deep violet (critical).
 */
export function severityColor(severity: number): string {
  const s = Math.max(0, Math.min(1, severity))
  // #E9D5FF (low) → #6B21A8 (high), linear in RGB.
  const lerp = (a: number, b: number) => Math.round(a + (b - a) * s)
  const r = lerp(0xe9, 0x6b)
  const g = lerp(0xd5, 0x21)
  const b = lerp(0xff, 0xa8)
  return `#${[r, g, b].map((v) => v.toString(16).padStart(2, '0')).join('')}`
}

export function severityRgb(severity: number, alpha = 220): [number, number, number, number] {
  const hex = severityColor(severity)
  const r = parseInt(hex.slice(1, 3), 16)
  const g = parseInt(hex.slice(3, 5), 16)
  const b = parseInt(hex.slice(5, 7), 16)
  return [r, g, b, alpha]
}

/** Pixel road width from expected clearance minutes (clamped 4..22px). */
export function clearanceWidth(minutes: number): number {
  const m = Math.max(0, minutes)
  return Math.min(22, 4 + m * 0.3)
}

export function tierColor(tier: string): string {
  if (tier === 'critical') return '#CF202F'
  if (tier === 'high') return '#ED702F'
  return '#0052FF'
}