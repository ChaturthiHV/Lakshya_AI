import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { register } from '../../api/student/auth'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import useAuth from '../../hooks/useAuth'

export default function RegisterPage() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const [v, setV] = useState({ name: '', email: '', usn: '', password: '' })
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setV((p) => ({ ...p, [k]: e.target.value }))

  if (user) return <Navigate to="/app" replace />

  async function submit(e) {
    e.preventDefault()
    setBusy(true)
    setError(null)
    try {
      await register({ ...v, usn: v.usn.trim().toUpperCase() })
      await signIn(v.email, v.password)
      navigate('/app', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <main className="grid min-h-[70vh] place-items-center bg-gradient-to-b from-mist to-white px-5 py-12">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl border border-brand-100 bg-white p-7 shadow-card">
        <img src="/assets/logo-mark.png" alt="" className="mx-auto h-14 w-auto" />
        <h1 className="mt-3 text-center text-2xl font-bold text-navy">Create your account</h1>
        <Field className="mt-6" id="name" label="Full name" required autoComplete="name" value={v.name} onChange={set('name')} />
        <Field className="mt-4" id="email" type="email" label="Email" required autoComplete="email" value={v.email} onChange={set('email')} />
        <Field className="mt-4" id="usn" label="USN" required value={v.usn} onChange={set('usn')} hint="Stored securely on the server. It is never sent to the AI copilot or shown to others." />
        <Field className="mt-4" id="password" type="password" label="Password" required minLength={8} autoComplete="new-password" value={v.password} onChange={set('password')} hint="At least 8 characters." />
        {error && <Alert tone="error" className="mt-4">{error}</Alert>}
        <Button type="submit" disabled={busy} className="mt-5 w-full">{busy ? 'Please wait…' : 'Sign up'}</Button>
        <Link to="/login" className="mt-4 block text-center text-[12.5px] font-medium text-navy hover:text-brand">Already have an account? Sign in</Link>
      </form>
    </main>
  )
}
