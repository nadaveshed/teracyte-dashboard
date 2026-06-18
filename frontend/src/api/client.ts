/**
 * Typed HTTP client for the backend API.
 * All methods throw ApiClientError (with HTTP status) on non-2xx responses.
 * Use withAuth() from useAuth to inject tokens and handle 401 → refresh automatically.
 */

import type {
  HistoryImageResponse,
  HistoryPage,
  ProcessedImageResponse,
  SnapshotResponse,
  StatsResponse,
  TokenResponse,
  UserResponse,
} from '../types/api'

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? ''

/** Thrown on non-2xx responses. status holds the HTTP code for caller branching. */
export class ApiClientError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
    this.name = 'ApiClientError'
  }
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  accessToken?: string | null,
): Promise<T> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    ...(options.headers as Record<string, string> | undefined),
  }
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`

  const response = await fetch(`${API_BASE}${path}`, { ...options, headers })

  if (!response.ok) {
    let detail = response.statusText
    try {
      const body = await response.json()
      detail = body.detail ?? detail
    } catch { /* keep statusText */ }
    throw new ApiClientError(response.status, String(detail))
  }

  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export const api = {
  login: (username: string, password: string) =>
    request<TokenResponse>('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),

  refresh: (refreshToken: string) =>
    request<TokenResponse>('/api/auth/refresh', { method: 'POST', body: JSON.stringify({ refresh_token: refreshToken }) }),

  me: (accessToken: string) =>
    request<UserResponse>('/api/auth/me', {}, accessToken),

  /** Primary polling endpoint — image + results + is_new in one call. */
  snapshot: (accessToken: string) =>
    request<SnapshotResponse>('/api/snapshot', {}, accessToken),

  history: (accessToken: string, limit = 50, offset = 0) =>
    request<HistoryPage>(`/api/history?limit=${limit}&offset=${offset}`, {}, accessToken),

  /** Lazy-loads the original PNG for a history entry. */
  historyImage: (accessToken: string, imageId: string) =>
    request<HistoryImageResponse>(`/api/history/${imageId}/image`, {}, accessToken),

  stats: (accessToken: string) =>
    request<StatsResponse>('/api/stats', {}, accessToken),

  /** Returns CLAHE-processed PNG (cached after first call). */
  processImage: (accessToken: string, imageId: string) =>
    request<ProcessedImageResponse>(`/api/process/${imageId}`, {}, accessToken),
}
