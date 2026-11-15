import { api, setToken } from '../client'

export const register = (body) => api.post('/auth/register', body)

export async function login(email, password) {
  const res = await api.post('/auth/login', { email, password })
  setToken(res.access_token)
  return res
}

export async function logout() {
  try {
    await api.post('/auth/logout')
  } finally {
    setToken(null)
  }
}

export const me = () => api.get('/auth/me')

// Consent note and Gemini opt-out (feature A3)
export const getConsent = () => api.get('/consent')
export const saveConsent = (geminiAllowed) => api.post('/consent', { gemini_allowed: geminiAllowed })
