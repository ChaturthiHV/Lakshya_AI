// The only file that talks to FastAPI. Token is sent as "Authorization: Bearer".
const BASE = (import.meta.env.VITE_API_URL || 'http://localhost:8000').replace(/\/$/, '')
const KEY = 'lakshya_token'

let token = null
try {
  token = sessionStorage.getItem(KEY)
} catch {
  /* storage can be blocked; the token then lives in memory only */
}

export const getToken = () => token

export function setToken(value) {
  token = value
  try {
    if (value) sessionStorage.setItem(KEY, value)
    else sessionStorage.removeItem(KEY)
  } catch {
    /* ignore */
  }
}

export class ApiError extends Error {
  constructor(status, message, code) {
    super(message)
    this.status = status
    this.code = code
  }
}

function messageFrom(detail, fallback) {
  if (!detail) return fallback
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) return detail.map((d) => d.msg || String(d)).join('; ')
  return detail.message || fallback
}

async function request(method, path, { body, params, form } = {}) {
  const url = new URL(BASE + path)
  Object.entries(params || {}).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== '') url.searchParams.set(k, v)
  })
  const headers = {}
  if (token) headers.Authorization = `Bearer ${token}`
  let payload
  if (form) payload = form
  else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  let res
  try {
    res = await fetch(url, { method, headers, body: payload })
  } catch {
    throw new ApiError(0, 'Cannot reach the server. Check your connection and try again.', 'network')
  }
  if (res.status === 401 && token) {
    setToken(null)
    window.dispatchEvent(new Event('lakshya:unauthorized'))
  }
  if (res.status === 204) return null
  const data = await res.json().catch(() => null)
  if (!res.ok) {
    throw new ApiError(
      res.status,
      messageFrom(data?.detail, `Request failed (${res.status})`),
      data?.detail?.code,
    )
  }
  return data
}

export const api = {
  get: (path, params) => request('GET', path, { params }),
  post: (path, body, params) => request('POST', path, { body, params }),
  put: (path, body, params) => request('PUT', path, { body, params }),
  del: (path, params) => request('DELETE', path, { params }),
  upload: (path, form, params) => request('POST', path, { form, params }),
}
