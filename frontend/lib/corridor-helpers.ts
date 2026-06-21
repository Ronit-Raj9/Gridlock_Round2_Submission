import type { Corridor } from '@/types/api'

export function corridorName(corridors: Corridor[], id: number): string {
  return corridors.find((c) => c.id === id)?.name ?? `Corridor ${id}`
}

export function corridorMap(corridors: Corridor[]): Record<number, string> {
  return Object.fromEntries(corridors.map((c) => [c.id, c.name]))
}