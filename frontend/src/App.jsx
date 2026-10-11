import { useEffect, useState } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import Public from './components/Public'
import Shell from './components/Shell'
import Auth from './pages/Auth'
import Verify from './pages/Verify'
import { Terms, Privacy } from './pages/Legal'
export default function App() {
  const [token, setToken] = useState(localStorage.getItem('token')), [dark, setDark] = useState(localStorage.getItem('dark') === '1')
  useEffect(() => { document.documentElement.classList.toggle('dark', dark); localStorage.setItem('dark', dark ? '1' : '0') }, [dark])
  const onAuth = (t, n) => { localStorage.setItem('token', t); localStorage.setItem('name', n); setToken(t) }
  const logout = () => { localStorage.removeItem('token'); localStorage.removeItem('name'); setToken(null) }
  const toggle = () => setDark(d => !d)
  if (token) return <Shell dark={dark} toggle={toggle} logout={logout} />
  return <Public dark={dark} toggle={toggle}><Routes><Route path="/login" element={<Auth mode="login" onAuth={onAuth} />} /><Route path="/register" element={<Auth mode="register" onAuth={onAuth} />} /><Route path="/verify" element={<Verify onAuth={onAuth} />} /><Route path="/terms" element={<Terms />} /><Route path="/privacy" element={<Privacy />} /><Route path="*" element={<Navigate to="/login" />} /></Routes></Public>
}
