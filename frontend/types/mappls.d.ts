import type { MapplsSdk } from '@/lib/mappls-sdk'

declare global {
  interface Window {
    mappls?: MapplsSdk
  }
}

export {}