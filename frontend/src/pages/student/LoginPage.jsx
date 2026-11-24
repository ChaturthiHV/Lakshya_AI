import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate } from 'react-router-dom'
import Alert from '../../components/ui/Alert'
import AuthCard from '../../components/ui/AuthCard'
import Button from '../../components/ui/Button'
import Field from '../../components/ui/Field'
import useAuth from '../../hooks/useAuth'
import { VTU_COLLEGES } from '../../data/colleges'

export default function LoginPage() {
  const { user, signIn } = useAuth()
  const navigate = useNavigate()
  const loc = useLocation()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [selectedCollege, setSelectedCollege] = useState('')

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

  const collegeInfo = VTU_COLLEGES.find((c) => c.name === selectedCollege)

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

      {/* VTU College Placement Benchmark */}
      <div className="mt-6 rounded-2xl border border-brand-100 bg-brand-50/50 p-4 text-left">
        <label htmlFor="college-placement" className="block text-[12.5px] font-semibold text-navy">
          🎓 Check your College Placement Benchmark
        </label>
        <p className="mt-0.5 text-[11.5px] text-ink/70">
          Compare highest & average packages across 160+ VTU engineering colleges.
        </p>
        <select
          id="college-placement"
          className="mt-2.5 w-full rounded-xl border border-brand-200 bg-white px-3 py-2 text-[13px] text-navy shadow-sm focus:border-lk-btn focus:outline-none focus:ring-1 focus:ring-lk-btn"
          value={selectedCollege}
          onChange={(e) => setSelectedCollege(e.target.value)}
        >
          <option value="">Select your VTU College…</option>
          {VTU_COLLEGES.map((c) => (
            <option key={c.s_no} value={c.name}>
              {c.name}
            </option>
          ))}
        </select>

        {collegeInfo && (
          <div className="mt-3 rounded-xl border border-brand-200 bg-white p-3 shadow-xs">
            <p className="text-[12.5px] font-bold text-navy">{collegeInfo.name}</p>
            <div className="mt-2 grid grid-cols-2 gap-2 text-[12px]">
              <div className="rounded-lg bg-emerald-50 p-2">
                <span className="block text-[11px] font-medium text-emerald-700">Highest Package</span>
                <span className="font-bold text-emerald-900">{collegeInfo.highest}</span>
              </div>
              <div className="rounded-lg bg-blue-50 p-2">
                <span className="block text-[11px] font-medium text-blue-700">Average Package</span>
                <span className="font-bold text-blue-900">{collegeInfo.average}</span>
              </div>
            </div>
            <p className="mt-2 text-[11px] text-ink/60">
              Lakshya AI personalizes your roadmap to reach your dream placement goal.
            </p>
          </div>
        )}
      </div>
    </AuthCard>
  )
}

