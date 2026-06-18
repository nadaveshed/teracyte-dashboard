import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, renderHook, waitFor } from '@testing-library/react'
import { type ReactNode } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiClientError } from '../api/client'
import { AuthProvider } from '../hooks/AuthProvider'
import { useAuth } from '../hooks/useAuth'
import { clearAuth, loadAuth } from '../utils/authStorage'

vi.mock('../api/client', async (importOriginal) => {
  const actual = await importOriginal<typeof import('../api/client')>()
  return {
    ...actual,
    api: {
      login: vi.fn(),
      refresh: vi.fn(),
      me: vi.fn(),
      snapshot: vi.fn(),
      history: vi.fn(),
      historyImage: vi.fn(),
      stats: vi.fn(),
      processImage: vi.fn(),
    },
  }
})

const mockApi = vi.mocked(api)

const makeTokens = (overrides = {}) => ({
  access_token: 'access_tok',
  refresh_token: 'refresh_tok',
  token_type: 'bearer',
  expires_in: 60,
  ...overrides,
})

function Wrapper({ children }: { children: ReactNode }) {
  const qc = new QueryClient()
  return (
    <QueryClientProvider client={qc}>
      <AuthProvider>{children}</AuthProvider>
    </QueryClientProvider>
  )
}

describe('useAuth', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    clearAuth()
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('starts unauthenticated', () => {
    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.accessToken).toBeNull()
  })

  it('login sets authenticated state', async () => {
    mockApi.login.mockResolvedValue(makeTokens())
    mockApi.me.mockResolvedValue({ username: 'alice' })

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    await act(async () => {
      await result.current.login('alice', 'secret')
    })

    expect(result.current.isAuthenticated).toBe(true)
    expect(result.current.username).toBe('alice')
    expect(result.current.accessToken).toBe('access_tok')
  })

  it('login sets error on failure', async () => {
    mockApi.login.mockRejectedValue(new ApiClientError(401, 'Invalid credentials'))

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    await act(async () => {
      await result.current.login('alice', 'wrong')
    })

    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.error).toBe('Invalid credentials')
  })

  it('logout clears state', async () => {
    mockApi.login.mockResolvedValue(makeTokens())
    mockApi.me.mockResolvedValue({ username: 'alice' })

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    await act(async () => {
      await result.current.login('alice', 'secret')
    })
    act(() => result.current.logout())

    expect(result.current.isAuthenticated).toBe(false)
    expect(result.current.accessToken).toBeNull()
    expect(loadAuth()).toBeNull()
  })

  it('restores session from sessionStorage on mount', async () => {
    sessionStorage.setItem(
      'teracyte_auth',
      JSON.stringify({
        accessToken: 'stored_access',
        refreshToken: 'stored_refresh',
        expiresAt: Date.now() + 60_000,
        username: 'alice',
      }),
    )

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })

    await waitFor(() => {
      expect(result.current.isInitializing).toBe(false)
    })

    expect(result.current.isAuthenticated).toBe(true)
    expect(result.current.username).toBe('alice')
    expect(result.current.accessToken).toBe('stored_access')
  })

  it('withAuth retries on 401 after refresh', async () => {
    mockApi.login.mockResolvedValue(makeTokens())
    mockApi.me.mockResolvedValue({ username: 'alice' })
    mockApi.refresh.mockResolvedValue(makeTokens({ access_token: 'new_access' }))

    const apiFn = vi
      .fn()
      .mockRejectedValueOnce(new ApiClientError(401, 'Expired'))
      .mockResolvedValueOnce({ data: 'ok' })

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    await act(async () => {
      await result.current.login('alice', 'secret')
    })

    let response: unknown
    await act(async () => {
      response = await result.current.withAuth(apiFn)
    })

    expect(mockApi.refresh).toHaveBeenCalledOnce()
    expect(apiFn).toHaveBeenCalledTimes(2)
    expect(response).toEqual({ data: 'ok' })
  })

  it('withAuth calls logout on 403', async () => {
    mockApi.login.mockResolvedValue(makeTokens())
    mockApi.me.mockResolvedValue({ username: 'alice' })

    const apiFn = vi.fn().mockRejectedValue(new ApiClientError(403, 'Forbidden'))

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    await act(async () => {
      await result.current.login('alice', 'secret')
    })

    await act(async () => {
      try {
        await result.current.withAuth(apiFn)
      } catch {
        // expected
      }
    })

    await waitFor(() => {
      expect(result.current.isAuthenticated).toBe(false)
    })
  })

  it('deduplicates concurrent refresh calls', async () => {
    mockApi.login.mockResolvedValue(makeTokens())
    mockApi.me.mockResolvedValue({ username: 'alice' })
    mockApi.refresh.mockResolvedValue(makeTokens({ access_token: 'refreshed' }))

    const apiFn = vi.fn().mockRejectedValue(new ApiClientError(401, 'Expired'))

    const { result } = renderHook(() => useAuth(), { wrapper: Wrapper })
    await act(async () => {
      await result.current.login('alice', 'secret')
    })

    await act(async () => {
      await Promise.allSettled([
        result.current.withAuth(apiFn),
        result.current.withAuth(apiFn),
        result.current.withAuth(apiFn),
      ])
    })

    // Three concurrent 401s should result in only one /refresh call.
    expect(mockApi.refresh).toHaveBeenCalledOnce()
  })
})
