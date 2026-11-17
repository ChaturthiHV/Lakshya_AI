import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'
import { register } from '../../api/student/auth'
import Alert from '../../components/ui/Alert'
import AuthCard from '../../components/ui/AuthCard'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import useAuth from '../../hooks/useAuth'

const EMPTY = { name: '', email: '', verifyEmail: '', password: '', confirmPassword: '' }

// Client-side checks. The server still validates everything again.
function validate(v) {
  const errors = {}
  if (v.name.trim().length < 2) errors.name = 'Enter your full name.'
  if (v.email.trim().toLowerCase() !== v.verifyEmail.trim().toLowerCase())
    errors.verifyEmail = 'Email addresses do not match.'
  if (v.password.length < 8) errors.password = 'Use at least 8 characters.'
  if (v.password !== v.confirmPassword) errors.confirmPassword = 'Passwords do not match.'
  return errors
}

export default function RegisterPage() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const [v, setV] = useState(EMPTY)
  const [errors, setErrors] = useState({})
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const set = (k) => (e) => setV((p) => ({ ...p, [k]: e.target.value }))

  if (user) return <Navigate to="/app" replace />

  async function submit(e) {
    e.preventDefault()
    setError(null)
    const found = validate(v)
    setErrors(found)
    if (Object.keys(found).length) return
    setBusy(true)
    try {
      const email = v.email.trim().toLowerCase()
      await register({ name: v.name.trim(), email, password: v.password })
      await signIn(email, v.password)
      navigate('/app', { replace: true })
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <AuthCard
      title="Create your account"
      subtitle="Build your roadmap in a few minutes."
      footer={
        <>
          Already have an account?{' '}
          <Link to="/login" className="font-semibold text-lk-btn hover:underline">
            Log in
          </Link>
        </>
      }
    >
      <form onSubmit={submit} className="mt-6 space-y-4">
        <Field
          id="name"
          label="Name"
          required
          autoComplete="name"
          value={v.name}
          onChange={set('name')}
          error={errors.name}
        />
        <Field
          id="email"
          type="email"
          label="Email"
          required
          autoComplete="email"
          placeholder="you@example.com"
          value={v.email}
          onChange={set('email')}
        />
        <Field
          id="verify-email"
          type="email"
          label="Verify email"
          required
          autoComplete="off"
          onPaste={(e) => e.preventDefault()}
          value={v.verifyEmail}
          onChange={set('verifyEmail')}
          error={errors.verifyEmail}
        />
        <Field
          id="password"
          type="password"
          label="Password"
          required
          minLength={8}
          autoComplete="new-password"
          value={v.password}
          onChange={set('password')}
          error={errors.password}
          hint="At least 8 characters."
        />
        <Field
          id="confirm-password"
          type="password"
          label="Confirm password"
          required
          autoComplete="new-password"
          value={v.confirmPassword}
          onChange={set('confirmPassword')}
          error={errors.confirmPassword}
        />
        {error && <Alert tone="error">{error}</Alert>}
        <Button type="submit" disabled={busy} className="w-full !py-3 !text-[14px]">
          {busy ? 'Please wait…' : 'Create account'}
        </Button>
      </form>
    </AuthCard>
  )
}
