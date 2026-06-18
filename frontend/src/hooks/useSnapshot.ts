/**
 * TanStack Query hook for the live snapshot poll (5 s interval).
 * Handles 401/403 → logout. placeholderData keeps UI stable between ticks.
 */
import { useQuery } from '@tanstack/react-query'
import { useCallback } from 'react'
import { ApiClientError, api } from '../api/client'
import type { SnapshotResponse } from '../types/api'
import { useAuth } from './useAuth'

const POLL_INTERVAL_MS = 5_000

export const SNAPSHOT_QUERY_KEY = ['snapshot'] as const

export function useSnapshot() {
  const { withAuth, logout } = useAuth()

  const fetchSnapshot = useCallback(async (): Promise<SnapshotResponse> => {
    try {
      return await withAuth((token) => api.snapshot(token))
    } catch (err) {
      if (err instanceof ApiClientError && (err.status === 401 || err.status === 403)) {
        logout()
      }
      throw err
    }
  }, [withAuth, logout])

  const query = useQuery<SnapshotResponse, Error, SnapshotResponse>({
    queryKey: SNAPSHOT_QUERY_KEY,
    queryFn: fetchSnapshot,
    refetchInterval: POLL_INTERVAL_MS,
    placeholderData: (prev) => prev,   // no UI flicker between ticks
    refetchOnWindowFocus: false,
    retry: false,                       // don't hide 401/502 with auto-retry
  })

  return {
    snapshot: query.data ?? null,
    isPolling: query.isFetching,
    error: query.isError ? (query.error?.message ?? 'Polling failed') : null,
    refresh: query.refetch,
  }
}
