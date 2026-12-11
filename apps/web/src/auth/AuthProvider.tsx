import { useCallback, useState, type ReactNode } from 'react'
import { ApiError } from '../api/ApiError'
import { AuthContext } from './useApi'
import { readSessionDetails } from './sessionDetails'

export function AuthProvider({ children }: { children: ReactNode }) {
  const [{ token, sessionMessage }, setSession] = useState<{ token: string | null, sessionMessage: string }>({
    token: null,
    sessionMessage: '',
  })

  const apiFetch = useCallback(async (path: string, options: RequestInit = {}) => {
    const url = new URL(path, window.location.origin)
    if (url.origin !== window.location.origin) {
      throw new Error('Invalid API URL.')
    }

    const headers = new Headers(options.headers)
    if (!headers.has('Accept')) headers.set('Accept', 'application/json')
    if (token) headers.set('Authorization', 'Bearer ' + token)

    const response = await fetch(url, { ...options, headers })
    if (response.ok) return response

    if (response.status === 401 && token) {
      setSession(current => current.token === token
        ? { token: null, sessionMessage: 'Your session has expired. Please sign in again.' }
        : current)
      throw new ApiError(response.status, 'Your session has expired.')
    }
    if (response.status === 401 && url.pathname === '/api/login') {
      throw new ApiError(response.status, 'Incorrect email or password.')
    }
    if (response.status === 403) throw new ApiError(response.status, 'Access denied.')

    const body = await response.json().catch(() => null)
    const message = body?.message ?? body?.detail
    const errorMessage = typeof message === 'string' ? message : `Request failed (HTTP ${response.status}).`
    throw new ApiError(response.status, errorMessage, body)
  }, [token])

  const login = useCallback(async (email: string, password: string) => {
    setSession(current => ({ ...current, sessionMessage: '' }))
    const response = await apiFetch('/api/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email, password }),
    })
    const data = await response.json()
    if (!data.token || typeof data.token !== 'string') {
      throw new Error('The API response is missing a token.')
    }
    setSession({ token: data.token, sessionMessage: '' })
  }, [apiFetch])

  const logout = useCallback(() => {
    setSession({ token: null, sessionMessage: '' })
  }, [])

  const sessionDetails = token ? readSessionDetails(token) : null
  const value = { apiFetch, login, logout, loggedIn: Boolean(token), sessionMessage, sessionDetails }
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
