import { createContext, useContext } from 'react'
import type { readSessionDetails } from './sessionDetails'

type AuthContextValue = {
  apiFetch: (path: string, options?: RequestInit) => Promise<Response>
  login: (email: string, password: string) => Promise<void>
  logout: () => void
  loggedIn: boolean
  sessionMessage: string
  sessionDetails: ReturnType<typeof readSessionDetails>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useApi() {
  const auth = useContext(AuthContext)
  if (!auth) throw new Error('useApi must be used inside an AuthProvider.')
  return auth
}
