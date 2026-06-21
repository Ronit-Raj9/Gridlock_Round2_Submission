'use client'

import { useUiStore } from '@/stores/ui-store'
import type { ShiftId } from '@/types/domain'

export function useShiftContext() {
  const date = useUiStore((s) => s.date)
  const shift = useUiStore((s) => s.shift)
  const setDate = useUiStore((s) => s.setDate)
  const setShift = useUiStore((s) => s.setShift)
  return { date, shift: shift as ShiftId, setDate, setShift }
}