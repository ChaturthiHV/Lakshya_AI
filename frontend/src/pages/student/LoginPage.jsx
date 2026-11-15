import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import useAuth from '../../hooks/useAuth'

export default function LoginPage() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const loc = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  if (user) return <Navigate to="/app" replace />

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await signIn(email, password)
      navigate(loc.state?.from || '/app', { replace: true })
    } catch (err) {
      setError(err.status === 429 ? 'Too many attempts. Please wait a few minutes and try again.' : err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-[70vh] place-items-center bg-gradient-to-b from-mist to-white px-5 py-12">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-brand-100 bg-white p-7 shadow-card">
        <img src="/assets/logo-mark.png" alt="" className="mx-auto h-14 w-auto" />
        <h1 className="mt-3 text-center text-2xl font-bold text-navy">Welcome back</h1>
        <p className="mt-1 text-center text-[13px] text-ink/60">Plan · Learn · Grow with Lakshya</p>
        <Field className="mt-6" id="email" type="email" label="Email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Field className="mt-4" id="password" type="password" label="Password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        {error && <Alert tone="error" className="mt-4">{error}</Alert>}
        <Button type="submit" disabled={busy} className="mt-5 w-full">{busy ? 'Please wait…' : 'Sign in'}</Button>
        <Link to="/register" className="mt-4 block text-center text-[12.5px] font-medium text-navy hover:text-brand">New here? Create an account</Link>
      </form>
    </main>
  )
}
