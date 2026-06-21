import { create } from 'zustand'
import { persist } from 'zustand/middleware'
import { User, UserRole } from './types'
import { mockUser } from './fixtures'

const MOCK_USERS: Record<string, Partial<User> & { password: string }> = {
  dispatcher: {
    id: 'user-1',
    name: 'Rajesh Kumar',
    email: 'rajesh@btp.gov.in',
    role: 'dispatcher',
    division: 'North Zone',
    password: 'password',
  },
  analyst: {
    id: 'user-2',
    name: 'Priya Sharma',
    email: 'priya@btp.gov.in',
    role: 'analyst',
    division: 'Central Division',
    password: 'password',
  },
  officer: {
    id: 'user-3',
    name: 'Vikram Singh',
    email: 'vikram@btp.gov.in',
    role: 'officer',
    division: 'South Zone',
    password: 'password',
  },
  admin: {
    id: 'user-4',
    name: 'Dr. Ananya Patel',
    email: 'ananya@btp.gov.in',
    role: 'admin',
    division: 'Administration',
    password: 'password',
  },
}

interface AuthState {
  user: User | null
  isLoading: boolean
  error: string | null
  login: (email: string, password: string, role: UserRole) => Promise<void>
  logout: () => void
  switchRole: (role: UserRole) => Promise<void>
}

export const useAuth = create<AuthState>()(
  persist(
    (set) => ({
      user: null,
      isLoading: false,
      error: null,
      login: async (email: string, password: string, role: UserRole) => {
        set({ isLoading: true, error: null })
        // Simulate API delay
        await new Promise((resolve) => setTimeout(resolve, 500))

        const mockUserData = MOCK_USERS[role]
        if (mockUserData && mockUserData.password === password) {
          const { password: _, ...userData } = mockUserData
          set({
            user: {
              ...userData,
              avatar: `https://api.dicebear.com/7.x/avataaars/svg?seed=${userData.name}`,
            } as User,
            isLoading: false,
          })
        } else {
          set({
            error: 'Invalid credentials',
            isLoading: false,
          })
          throw new Error('Invalid credentials')
        }
      },
      logout: () => {
        set({ user: null })
      },
      switchRole: async (role: UserRole) => {
        set({ isLoading: true })
        await new Promise((resolve) => setTimeout(resolve, 300))
        const mockUserData = MOCK_USERS[role]
        if (mockUserData) {
          const { password: _, ...userData } = mockUserData
          set({
            user: {
              ...userData,
              avatar: `https://api.dicebear.com/7.x/avataaars/svg?seed=${userData.name}`,
            } as User,
            isLoading: false,
          })
        }
      },
    }),
    {
      name: 'prahariauth-storage',
      partialize: (state) => ({ user: state.user }),
    },
  ),
)
