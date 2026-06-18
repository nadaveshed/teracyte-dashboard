/** Persist auth session across page reloads (tab-scoped). */

const STORAGE_KEY = 'teracyte_auth'

export interface StoredAuth {
  accessToken: string
  refreshToken: string
  expiresAt: number
  username: string
}

export function loadAuth(): StoredAuth | null {
  try {
    const raw = sessionStorage.getItem(STORAGE_KEY)
    if (!raw) return null
    const parsed = JSON.parse(raw) as StoredAuth
    if (
      !parsed.accessToken ||
      !parsed.refreshToken ||
      typeof parsed.expiresAt !== 'number' ||
      !parsed.username
    ) {
      return null
    }
    return parsed
  } catch {
    return null
  }
}

export function saveAuth(data: StoredAuth): void {
  try {
    sessionStorage.setItem(STORAGE_KEY, JSON.stringify(data))
  } catch {
    // Private browsing / quota — ignore, in-memory auth still works.
  }
}

export function clearAuth(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY)
  } catch {
    // ignore
  }
}
