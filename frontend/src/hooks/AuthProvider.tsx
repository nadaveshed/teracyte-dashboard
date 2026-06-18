/**
 * JWT auth context + provider. Tokens in React state + sessionStorage (tab-scoped).
 * Proactive refresh 15 s before expiry; reactive refresh on 401; dedup lock for concurrent refreshes.
 */
import {
  createContext,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'
import { api, ApiClientError } from '../api/client'
import type { TokenResponse } from '../types/api'
import { clearAuth, loadAuth, saveAuth } from '../utils/authStorage'

const REFRESH_BUFFER_MS = 15_000
const EXPIRY_CHECK_INTERVAL_MS = 5_000

interface AuthState {
  accessToken: string | null
  refreshToken: string | null
  username: string | null
  isAuthenticated: boolean
  isInitializing: boolean
  isLoading: boolean
  error: string | null
}

export interface AuthContextValue extends AuthState {
  login: (username: string, password: string) => Promise<void>
  logout: () => void
  /** Inject token, retry once on 401 (with refresh), logout on 403. */
  withAuth: <T>(fn: (token: string) => Promise<T>) => Promise<T>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

function readInitialAuth() {
  const stored = loadAuth()
  if (!stored) {
    return {
      accessToken: null as string | null,
      refreshToken: null as string | null,
      username: null as string | null,
      isInitializing: false,
    }
  }
  return {
    accessToken: stored.accessToken,
    refreshToken: stored.refreshToken,
    username: stored.username,
    isInitializing: true,
  }
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const initial = readInitialAuth()
  const [accessToken, setAccessToken] = useState<string | null>(initial.accessToken)
  const [refreshToken, setRefreshToken] = useState<string | null>(initial.refreshToken)
  const [username, setUsername] = useState<string | null>(initial.username)
  const [isInitializing, setIsInitializing] = useState(initial.isInitializing)
  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const refreshTokenRef = useRef<string | null>(initial.refreshToken)
  const expiresAtRef = useRef<number | null>(loadAuth()?.expiresAt ?? null)
  const refreshPromiseRef = useRef<Promise<string> | null>(null)
  const usernameRef = useRef<string | null>(initial.username)

  const persistSession = useCallback(
    (tokens: TokenResponse, user: string) => {
      const expiresAt = Date.now() + tokens.expires_in * 1000
      saveAuth({
        accessToken: tokens.access_token,
        refreshToken: tokens.refresh_token,
        expiresAt,
        username: user,
      })
      expiresAtRef.current = expiresAt
    },
    [],
  )

  const storeTokens = useCallback(
    (tokens: TokenResponse) => {
      setAccessToken(tokens.access_token)
      setRefreshToken(tokens.refresh_token)
      refreshTokenRef.current = tokens.refresh_token
      expiresAtRef.current = Date.now() + tokens.expires_in * 1000
      const user = usernameRef.current
      if (user) {
        persistSession(tokens, user)
      }
    },
    [persistSession],
  )

  const logout = useCallback(() => {
    setAccessToken(null)
    setRefreshToken(null)
    refreshTokenRef.current = null
    expiresAtRef.current = null
    refreshPromiseRef.current = null
    usernameRef.current = null
    setUsername(null)
    clearAuth()
  }, [])

  const refreshAccessToken = useCallback(async (): Promise<string> => {
    if (refreshPromiseRef.current) {
      return refreshPromiseRef.current
    }

    refreshPromiseRef.current = (async () => {
      const currentRefresh = refreshTokenRef.current
      if (!currentRefresh) {
        throw new ApiClientError(401, 'No refresh token')
      }
      const tokens = await api.refresh(currentRefresh)
      storeTokens(tokens)
      return tokens.access_token
    })()

    try {
      return await refreshPromiseRef.current
    } finally {
      refreshPromiseRef.current = null
    }
  }, [storeTokens])

  // Restore session after reload — refresh if access token expired.
  useEffect(() => {
    if (!isInitializing) return

    let cancelled = false

    const restore = async () => {
      const stored = loadAuth()
      if (!stored) {
        if (!cancelled) setIsInitializing(false)
        return
      }

      refreshTokenRef.current = stored.refreshToken
      expiresAtRef.current = stored.expiresAt
      usernameRef.current = stored.username
      setAccessToken(stored.accessToken)
      setRefreshToken(stored.refreshToken)
      setUsername(stored.username)

      const accessExpired = Date.now() >= stored.expiresAt - REFRESH_BUFFER_MS
      if (!accessExpired) {
        if (!cancelled) setIsInitializing(false)
        return
      }

      try {
        await refreshAccessToken()
      } catch {
        if (!cancelled) {
          setError('Session expired — please sign in again')
          logout()
        }
      } finally {
        if (!cancelled) setIsInitializing(false)
      }
    }

    void restore()
    return () => { cancelled = true }
  }, [isInitializing, refreshAccessToken, logout])

  // Proactive refresh — renew before expiry instead of waiting for 401.
  useEffect(() => {
    if (!accessToken || isInitializing) return

    const checkExpiry = async () => {
      const expiresAt = expiresAtRef.current
      if (!expiresAt) return
      if (Date.now() < expiresAt - REFRESH_BUFFER_MS) return

      try {
        await refreshAccessToken()
      } catch {
        setError('Session expired — please sign in again')
        logout()
      }
    }

    const id = window.setInterval(checkExpiry, EXPIRY_CHECK_INTERVAL_MS)
    return () => window.clearInterval(id)
  }, [accessToken, isInitializing, refreshAccessToken, logout])

  const login = useCallback(
    async (user: string, password: string) => {
      setIsLoading(true)
      setError(null)
      try {
        const tokens = await api.login(user, password)
        usernameRef.current = user
        storeTokens(tokens)
        const me = await api.me(tokens.access_token)
        usernameRef.current = me.username
        setUsername(me.username)
        persistSession(tokens, me.username)
      } catch (err) {
        const message = err instanceof ApiClientError ? err.message : 'Login failed'
        setError(message)
      } finally {
        setIsLoading(false)
      }
    },
    [storeTokens, persistSession],
  )

  const withAuth = useCallback(
    async <T,>(fn: (token: string) => Promise<T>): Promise<T> => {
      if (!accessToken) {
        throw new ApiClientError(401, 'Not authenticated')
      }
      try {
        return await fn(accessToken)
      } catch (err) {
        if (err instanceof ApiClientError && err.status === 403) {
          setError('Access forbidden — please sign in again')
          logout()
          throw err
        }
        if (err instanceof ApiClientError && err.status === 401) {
          const newToken = await refreshAccessToken()
          return fn(newToken)
        }
        throw err
      }
    },
    [accessToken, refreshAccessToken, logout],
  )

  const value = useMemo<AuthContextValue>(
    () => ({
      accessToken,
      refreshToken,
      username,
      isAuthenticated: Boolean(accessToken),
      isInitializing,
      isLoading,
      error,
      login,
      logout,
      withAuth,
    }),
    [accessToken, refreshToken, username, isInitializing, isLoading, error, login, logout, withAuth],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
