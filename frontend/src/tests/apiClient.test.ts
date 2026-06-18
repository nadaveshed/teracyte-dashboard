import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiClientError } from '../api/client'

describe('ApiClientError', () => {
  it('stores status code', () => {
    const err = new ApiClientError(404, 'Not found')
    expect(err.status).toBe(404)
    expect(err.message).toBe('Not found')
    expect(err.name).toBe('ApiClientError')
  })

  it('is instanceof Error', () => {
    expect(new ApiClientError(500, 'err')).toBeInstanceOf(Error)
  })
})

describe('api.login', () => {
  beforeEach(() => {
    vi.stubGlobal('fetch', vi.fn())
  })
  afterEach(() => {
    vi.unstubAllGlobals()
  })

  it('posts credentials and returns token response', async () => {
    const mockTokens = {
      access_token: 'acc',
      refresh_token: 'ref',
      token_type: 'bearer',
      expires_in: 60,
    }
    vi.mocked(fetch).mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => mockTokens,
    } as Response)

    const result = await api.login('user', 'pass')
    expect(result).toEqual(mockTokens)
    expect(fetch).toHaveBeenCalledWith(
      '/api/auth/login',
      expect.objectContaining({ method: 'POST' }),
    )
  })

  it('throws ApiClientError on non-ok response', async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      status: 401,
      statusText: 'Unauthorized',
      json: async () => ({ detail: 'Invalid credentials' }),
    } as Response)

    await expect(api.login('bad', 'creds')).rejects.toBeInstanceOf(ApiClientError)
  })

  it('includes the status code in the thrown error', async () => {
    vi.mocked(fetch).mockResolvedValue({
      ok: false,
      status: 403,
      statusText: 'Forbidden',
      json: async () => ({ detail: 'Forbidden' }),
    } as Response)

    const err = await api.login('x', 'y').catch((e: unknown) => e)
    expect((err as ApiClientError).status).toBe(403)
  })
})
