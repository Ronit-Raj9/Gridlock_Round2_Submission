import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { DEFAULT_DATE, DEFAULT_SHIFT } from '@/config/constants'
import type { DrawerMode, ShiftId } from '@/types/domain'
import { DEMO_USER } from '@/lib/api/fixtures'

interface UiState {
  date: string
  shift: ShiftId
  drawer: DrawerMode
  drawerOpen: boolean
  sidebarPinned: boolean
  selectedCorridor: number | null
  selectedIncident: string | null
  connectionLive: boolean
  setDate: (date: string) => void
  setShift: (shift: ShiftId) => void
  setDrawer: (mode: DrawerMode, open?: boolean) => void
  setSidebarPinned: (pinned: boolean) => void
  setSelectedCorridor: (id: number | null) => void
  setSelectedIncident: (id: string | null) => void
  setConnectionLive: (live: boolean) => void
  user: typeof DEMO_USER
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      date: DEFAULT_DATE,
      shift: DEFAULT_SHIFT,
      drawer: 'actions',
      drawerOpen: true,
      sidebarPinned: true,
      selectedCorridor: null,
      selectedIncident: null,
      connectionLive: true,
      user: DEMO_USER,
      setDate: (date) => set({ date }),
      setShift: (shift) => set({ shift }),
      setDrawer: (mode, open = true) => set({ drawer: mode, drawerOpen: open }),
      setSidebarPinned: (sidebarPinned) => set({ sidebarPinned }),
      setSelectedCorridor: (selectedCorridor) => set({ selectedCorridor }),
      setSelectedIncident: (selectedIncident) => set({ selectedIncident }),
      setConnectionLive: (connectionLive) => set({ connectionLive }),
    }),
    { name: 'prahari-ui', partialize: (s) => ({ date: s.date, shift: s.shift, sidebarPinned: s.sidebarPinned }) },
  ),
)