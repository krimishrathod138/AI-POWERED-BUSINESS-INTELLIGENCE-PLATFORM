import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api, refreshAccessToken, setAccessToken, setOnAuthLost } from '../services/api'
import type { User } from '../types'

interface AuthState {
  user: User | null
  loading: boolean
  login: (email: string, password: string) => Promise<void>
  logout: () => Promise<void>
  setUser: (u: User) => void
}

const AuthCtx = createContext<AuthState | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    setOnAuthLost(() => { setAccessToken(null); setUser(null) })
    ;(async () => {
      const token = await refreshAccessToken()
      if (token) {
        try { setUser((await api.get('/auth/me')).data) } catch { setUser(null) }
      }
      setLoading(false)
    })()
  }, [])

  const login = useCallback(async (email: string, password: string) => {
    const r = await api.post('/auth/login', { email, password })
    setAccessToken(r.data.access_token)
    setUser(r.data.user)
  }, [])

  const logout = useCallback(async () => {
    try { await api.post('/auth/logout', {}) } finally {
      setAccessToken(null)
      setUser(null)
      localStorage.removeItem('iq-workspace')
    }
  }, [])

  const value = useMemo(() => ({ user, loading, login, logout, setUser }), [user, loading, login, logout])
  return <AuthCtx.Provider value={value}>{children}</AuthCtx.Provider>
}

export function useAuth() {
  const c = useContext(AuthCtx)
  if (!c) throw new Error('useAuth outside AuthProvider')
  return c
}
