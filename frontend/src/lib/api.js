async function call(path, opts = {}) {
  const t = localStorage.getItem('token')
  const r = await fetch(path, { ...opts, headers: { 'Content-Type': 'application/json', ...(t && { Authorization: `Bearer ${t}` }) } })
  if (r.status === 401 && !path.startsWith('/api/auth')) { localStorage.clear(); location.href = '/login'; throw new Error('Session expired') }
  if (!r.ok) { let m = 'Something went wrong. Try again.'; try { const d = (await r.json()).detail; if (typeof d === 'string') m = d } catch {} throw new Error(m) }
  return r.json()
}
export const get = p => call(p)
export const post = (p, b) => call(p, { method: 'POST', body: JSON.stringify(b) })
export const getRoadmap = () => get('/api/roadmap')
export const getGraph = () => get('/api/graph')
export const checkIn = (id, status) => post('/api/checkin', { id, status })
