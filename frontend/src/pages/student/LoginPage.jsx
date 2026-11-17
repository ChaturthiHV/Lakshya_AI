import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import Alert from '../../components/ui/Alert'
import AuthCard from '../../components/ui/AuthCard'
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
      await signIn(email.trim(), password)
      navigate(loc.state?.from || '/app', { replace: true })
    } catch (err) {
      setError(
        err.status === 429 ? 'Too many attempts. Please wait a few minutes and try again.' : err.message,
      )
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthCard
      title="Welcome back"
      subtitle="Log in to continue your plan."
      footer={
        <>
          New to Lakshya?{' '}
          <Link to="/register" className="font-semibold text-lk-btn hover:underline">
            Create an account
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="mt-6" noValidate={false}>
        <Field
          id="email"
          type="email"
          label="Email"
          required
          autoComplete="email"
          placeholder="you@example.com"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        <Field
          className="mt-4"
          id="password"
          type="password"
          label="Password"
          required
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
        {error && (
          <Alert tone="error" className="mt-4">
            {error}
          </Alert>
        )}
        <Button type="submit" disabled={busy} className="mt-6 w-full !py-3 !text-[14px]">
          {busy ? 'Please wait…' : 'Log In'}
        </Button>
      </form>
    </AuthCard>
  )
}
