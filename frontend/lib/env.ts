export const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? '/api/py'
export const SSE_BASE = process.env.NEXT_PUBLIC_SSE_BASE ?? '/api/stream/alerts'
export const BACKEND_URL = process.env.BACKEND_URL ?? 'http://127.0.0.1:8000'
/** When false (default), BFF returns errors instead of silent fixture fallback. */
export const ALLOW_FIXTURES = process.env.NEXT_PUBLIC_ALLOW_FIXTURES === 'true'