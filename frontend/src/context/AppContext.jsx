import { createContext, useContext, useEffect, useState, useCallback } from 'react'
import { api, getToken, setToken } from '../api'
import { resetStars } from '../stars'

const Ctx = createContext(null)

export function AppProvider({ children }) {
  const [user, setUser] = useState(null)
  const [meta, setMeta] = useState({ colleges: [], schemes: [], branches: [], goals: [], languages: [], consent_text: '' })
  const [loading, setLoading] = useState(true)
  const [toastMsg, setToastMsg] = useState('')
  const [quizRequest, setQuizRequest] = useState(null) // {skillId, mode}: a quiz another page asked the Skills page to open
  const [theme, setTheme] = useState(() => localStorage.getItem('lakshya-theme') || 'light')

  useEffect(() => {
    document.documentElement.dataset.theme = theme
    localStorage.setItem('lakshya-theme', theme)
  }, [theme])

  const toast = useCallback((msg) => {
    setToastMsg(msg)
    setTimeout(() => setToastMsg((cur) => (cur === msg ? '' : cur)), 3200)
  }, [])

  const refreshMeta = useCallback(async () => {
    try {
      const m = await api('/api/auth/meta')
      setMeta(m)
    } catch {
      // Backend might be waking up
    }
  }, [])

  const refreshMe = useCallback(async () => {
    if (!getToken()) {
      setUser(null)
      setLoading(false)
      return
    }
    try {
      const u = await api('/api/auth/me')
      setUser(u)
    } catch {
      setToken('')
      setUser(null)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    refreshMeta()
    refreshMe()
  }, [refreshMeta, refreshMe])

  const login = async (email, password, portal) => {
    const res = await api('/api/auth/login', { method: 'POST', body: { email, password, portal } })
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const registerStudent = async (payload) => {
    const res = await api('/api/auth/student/register', { method: 'POST', body: payload })
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const registerAdmin = async (payload) => {
    const res = await api('/api/auth/admin/register', { method: 'POST', body: payload })
    setToken(res.access_token)
    setUser(res.user)
    return res.user
  }

  const logout = () => {
    resetStars()
    setToken('')
    setUser(null)
    toast('Signed out')
  }

  const reportIssue = async (target_type, target_id, summary) => {
    await api('/api/student/academic/reports', {
      method: 'POST',
      body: { target_type, target_id, summary },
    })
    toast('Report sent to admin inbox')
  }

  return (
    <Ctx.Provider
      value={{
        user,
        meta,
        loading,
        theme,
        setTheme,
        toastMsg,
        toast,
        login,
        registerStudent,
        registerAdmin,
        logout,
        refreshMe,
        refreshMeta,
        reportIssue,
        quizRequest,
        setQuizRequest,
      }}
    >
      {children}
    </Ctx.Provider>
  )
}

export const useApp = () => useContext(Ctx)
