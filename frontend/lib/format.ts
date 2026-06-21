export function formatPercent(value: number, digits = 1): string {
  return `${value.toFixed(digits)}%`
}

export function formatMinutes(value: number, digits = 1): string {
  return `${value.toFixed(digits)}m`
}

export function formatDelta(value: number, unit = '', invert = false): string {
  const sign = invert ? (value < 0 ? '↑' : value > 0 ? '↓' : '') : value > 0 ? '↑' : value < 0 ? '↓' : ''
  const abs = Math.abs(value).toFixed(1)
  return `${sign}${abs}${unit}`
}

export function formatTime(iso: string): string {
  try {
    return new Date(iso).toLocaleTimeString('en-IN', { hour: '2-digit', minute: '2-digit' })
  } catch {
    return iso
  }
}

export function formatDate(date: string): string {
  try {
    return new Date(date).toLocaleDateString('en-IN', {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
    })
  } catch {
    return date
  }
}

export function corridorName(names: Record<number, string>, id: number): string {
  return names[id] ?? `Corridor ${id}`
}