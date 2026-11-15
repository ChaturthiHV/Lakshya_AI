import { createContext, useCallback, useEffect, useMemo, useState } from 'react'
import { getToken } from '../api/client'
import { login, logout, me } from '../api/student/auth'

export const AuthContext = createContext(null)

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null)
  const [loading, setLoading] = useState(Boolean(getToken()))

  const refresh = useCallback(async () => {
    try {
      const u = await me()
      setUser(u)
      return u
    } catch {
      setUser(null)
      return null
    }
  }, [])

  useEffect(() => {
    if (getToken()) refresh().finally(() => setLoading(false))
  }, [refresh])

  // api/client.js fires this when the server rejects the token (expiry).
  useEffect(() => {
    const onExpired = () => setUser(null)
    window.addEventListener('lakshya:unauthorized', onExpired)
    return () => window.removeEventListener('lakshya:unauthorized', onExpired)
  }, [])

  const value = useMemo(
    () => ({
      user,
      loading,
      refresh,
      signIn: async (email, password) => {
        await login(email, password)
        return refresh()
      },
      signOut: async () => {
        await logout().catch(() => {})
        setUser(null)
      },
    }),
    [user, loading, refresh],
  )

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}
