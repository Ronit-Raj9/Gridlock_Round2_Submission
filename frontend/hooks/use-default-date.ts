'use client'

import { useEffect, useRef } from 'react'
import { useQuery } from '@tanstack/react-query'
import { DEMO_DATES } from '@/config/constants'
import { api } from '@/lib/api/client'
import { useUiStore } from '@/stores/ui-store'

/**
 * On load, default the date context to the curated replay best_day (from
 * /events/meta). Falls back to frames demo_dates, then to the static list, so
 * the app still works if the events backend isn't up yet. The picker stays
 * user-controllable — we only snap once, and only to a valid date.
 */
export function useDefaultDate() {
  const date = useUiStore((s) => s.date)
  const setDate = useUiStore((s) => s.setDate)
  const snappedToBestDay = useRef(false)

  const { data: eventsMeta } = useQuery({
    queryKey: ['events-meta'],
    queryFn: api.eventsMeta,
    staleTime: 5 * 60_000,
    retry: 0,
  })

  const { data: frames } = useQuery({
    queryKey: ['frames-init'],
    queryFn: () => api.frames(DEMO_DATES[0]),
    staleTime: 60_000,
  })

  useEffect(() => {
    // Prefer the curated best_day exactly once when meta arrives.
    if (eventsMeta?.best_day && !snappedToBestDay.current) {
      snappedToBestDay.current = true
      if (eventsMeta.best_day !== date) setDate(eventsMeta.best_day)
      return
    }
    // Otherwise just keep the date valid against whatever date list we have.
    const validDates =
      eventsMeta?.dates?.length ? eventsMeta.dates : frames?.meta?.demo_dates ?? DEMO_DATES
    if (!validDates.includes(date)) {
      setDate(String(validDates[0] ?? DEMO_DATES[0]))
    }
  }, [eventsMeta, frames, date, setDate])
}
