import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import logoMark from '../assets/logo-mark.png'

const BRANCH_LABELS = {
  CSE: 'CSE',
  ISE: 'ISE',
  AIML: 'AIML',
  CSBS: 'CSBS',
  CSD: 'CSD (Design)',
  ECE: 'ECE',
}

function PasswordFields({ password, setPassword, confirm, setConfirm }) {
  const [show, setShow] = useState(false)
  const mismatch = confirm && password !== confirm
  return (
    <>
      <label className="grid gap-1 text-sm font-semibold">
        <span className="flex items-center justify-between">
          <span>Password (min 8 characters)</span>
          <button type="button" className="text-xs underline mut" onClick={() => setShow((s) => !s)}>
            {show ? 'Hide' : 'Show'}
          </button>
        </span>
        <input
          type={show ? 'text' : 'password'}
          required
          minLength={8}
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="new-password"
          placeholder="Create password"
        />
      </label>
      <label className="grid gap-1 text-sm font-semibold">
        Confirm password
        <input
          type={show ? 'text' : 'password'}
          required
          minLength={8}
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          autoComplete="new-password"
          placeholder="Re-enter password"
        />
        {mismatch && <span className="text-xs" style={{ color: 'var(--bad)' }}>Passwords do not match</span>}
      </label>
    </>
  )
}

function OtpBox({ sendPath, verifyPath, sendBody, otp, setOtp, verified, setVerified, resetKey }) {
  const [verifying, setVerifying] = useState(false)
  const [sent, setSent] = useState(null) // { email_hint, expires_in_minutes }
  const [sending, setSending] = useState(false)
  const [cooldown, setCooldown] = useState(0)
  const [msg, setMsg] = useState('')

  // picking a different student starts the verification over
  useEffect(() => {
    setSent(null)
    setOtp('')
    setVerified(false)
    setMsg('')
    setCooldown(0)
  }, [resetKey])

  useEffect(() => {
    if (cooldown <= 0) return undefined
    const t = setTimeout(() => setCooldown((c) => c - 1), 1000)
    return () => clearTimeout(t)
  }, [cooldown])

  const send = async () => {
    setSending(true)
    setMsg('')
    try {
      const res = await api(sendPath, { method: 'POST', body: sendBody })
      setSent(res)
      setOtp('')
      setVerified(false)
      setCooldown(60)
    } catch (ex) {
      setMsg(ex.message)
    } finally {
      setSending(false)
    }
  }

  const verify = async () => {
    if (otp.length !== 6) return setMsg('Enter the 6-digit OTP')
    setVerifying(true)
    setMsg('')
    try {
      await api(verifyPath, { method: 'POST', body: { ...sendBody, otp } })
      setVerified(true)
    } catch (ex) {
      setMsg(ex.message)
    } finally {
      setVerifying(false)
    }
  }

  return (
    <div className="grid gap-2 p-3 rounded-lg border-2 border-[var(--bd)] bg-[var(--bg)]">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-sm font-semibold">Verify your email</span>
        <button type="button" className="btn g s" disabled={sending || cooldown > 0} onClick={send}>
          {sending ? 'Sending...' : sent ? (cooldown > 0 ? `Resend in ${cooldown}s` : 'Resend OTP') : 'Send OTP'}
        </button>
      </div>
      {msg && <div className="text-xs font-semibold" style={{ color: 'var(--bad)' }}>{msg}</div>}
      {sent && (
        <>
          <div className="text-xs mut">
            We sent a 6-digit code to <b>{sent.email_hint}</b>. It is valid for {sent.expires_in_minutes} minutes.
            Check Spam if you do not see it.
          </div>
          <input
            readOnly={verified}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !verified) {
                e.preventDefault()
                verify()
              }
            }}
            type="text"
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={6}
            required
            value={otp}
            onChange={(e) => setOtp(e.target.value.replace(/\D/g, '').slice(0, 6))}
            placeholder="Enter 6-digit OTP"
            style={{ letterSpacing: '0.4em', fontWeight: 700 }}
          />
          {verified ? (
            <div className="text-sm font-semibold">✓ Email verified. Now create your password.</div>
          ) : (
            <button type="button" className="btn" disabled={verifying || otp.length !== 6} onClick={verify}>
              {verifying ? 'Verifying...' : 'Verify OTP'}
            </button>
          )}
        </>
      )}
    </div>
  )
}

function ForgotPasswordForm({ portal, onDone }) {
  const { toast } = useApp()
  const [email, setEmail] = useState('')
  const [otp, setOtp] = useState('')
  const [verified, setVerified] = useState(false)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')
  const address = email.trim().toLowerCase()
  const validEmail = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(address)

  const submit = async (e) => {
    e.preventDefault()
    if (!verified) return
    if (password !== confirm) return setErr('Passwords do not match')
    setBusy(true)
    setErr('')
    try {
      await api('/api/auth/password/reset', { method: 'POST', body: { email: address, portal, otp, new_password: password, confirm_password: confirm } })
      toast('Password changed. Sign in with your new password.')
      onDone()
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="grid gap-3" onSubmit={submit}>
      {err && <div className="alert text-sm font-semibold mb-0">{err}</div>}
      <label className="grid gap-1 text-sm font-semibold">
        Registered email
        <input type="email" required readOnly={verified} value={email} onChange={(e) => setEmail(e.target.value)} autoComplete="username" placeholder="your.email@gmail.com" />
      </label>
      <small className="mut">A code is sent only if this email has a registered {portal} account.</small>
      {validEmail && (
        <OtpBox
          sendPath="/api/auth/password/send-otp"
          verifyPath="/api/auth/password/verify-otp"
          sendBody={{ email: address, portal }}
          otp={otp}
          setOtp={setOtp}
          verified={verified}
          setVerified={setVerified}
          resetKey={address}
        />
      )}
      {validEmail && verified && (
        <>
          <PasswordFields password={password} setPassword={setPassword} confirm={confirm} setConfirm={setConfirm} />
          <button className="btn" disabled={busy}>
            {busy ? 'Saving...' : 'Change password'}
          </button>
        </>
      )}
      <div className="mt-2 pt-3 border-t-2 border-dashed border-[var(--ln)] flex justify-end">
        <button type="button" className="btn g s" onClick={onDone}>
          Back to Login
        </button>
      </div>
    </form>
  )
}

function LoginForm({ portal, onGoRegister, onForgot }) {
  const { login, toast } = useApp()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [showPwd, setShowPwd] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const submit = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await login(email, password, portal)
      toast('Signed in!')
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <form className="grid gap-3" onSubmit={submit}>
      {err && <div className="alert text-sm font-semibold mb-0">{err}</div>}
      <label className="grid gap-1 text-sm font-semibold">
        Email
        <input
          type="email"
          required
          value={email}
          onChange={(e) => setEmail(e.target.value)}
          autoComplete="username"
          placeholder={portal === 'admin' ? 'chaturthihvphotos@gmail.com' : 'your.email@gmail.com'}
        />
      </label>
      <label className="grid gap-1 text-sm font-semibold">
        <span className="flex items-center justify-between">
          <span>Password</span>
          <button type="button" className="text-xs underline mut" onClick={() => setShowPwd((s) => !s)}>
            {showPwd ? 'Hide' : 'Show'}
          </button>
        </span>
        <input
          type={showPwd ? 'text' : 'password'}
          required
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          autoComplete="current-password"
          placeholder="Enter password"
        />
      </label>
      <button type="button" className="text-sm underline font-semibold justify-self-end" onClick={onForgot}>
        Forgot password?
      </button>
      <button className="btn mt-1" disabled={busy}>
        {busy ? 'Signing in...' : portal === 'admin' ? 'Login as Admin' : 'Login as Student'}
      </button>

      <div className="mt-2 pt-3 border-t-2 border-dashed border-[var(--ln)] flex items-center justify-between gap-2 flex-wrap">
        <span className="text-sm mut">Not registered?</span>
        <button type="button" className="btn g s" onClick={onGoRegister}>
          Register
        </button>
      </div>
    </form>
  )
}

function StudentRegisterForm({ rosterMeta, onSwitchLogin }) {
  const { registerStudent, toast, meta } = useApp()
  const [semester, setSemester] = useState('')
  const [branch, setBranch] = useState('ALL')
  const [q, setQ] = useState('')
  const [results, setResults] = useState([])
  const [loadingList, setLoadingList] = useState(false)
  const [showAllRows, setShowAllRows] = useState(false)
  const [picked, setPicked] = useState(null)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [consent, setConsent] = useState(true)
  const [otp, setOtp] = useState('')
  const [verified, setVerified] = useState(false)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const semesters = rosterMeta.semesters || []
  const allBranches = rosterMeta.all_branches || ['AIML', 'CSBS', 'CSD', 'CSE', 'ECE', 'ISE']

  const activeBranchCounts = useMemo(() => {
    if (!semester) return rosterMeta.branch_totals || {}
    return semesters.find((s) => String(s.semester) === String(semester))?.branch_counts || {}
  }, [semester, semesters, rosterMeta.branch_totals])

  const sem3MissingBranch = String(semester) === '3' && branch !== 'ALL' && branch !== 'CSE'

  useEffect(() => {
    setPicked(null)
    setShowAllRows(false)
    setLoadingList(true)
    const params = new URLSearchParams()
    if (semester) params.set('semester', semester)
    if (branch && branch !== 'ALL') params.set('branch', branch)
    if (q.trim()) params.set('q', q.trim())
    params.set('limit', '1500')

    const t = setTimeout(() => {
      api(`/api/auth/roster/search?${params.toString()}`)
        .then((rows) => {
          setResults(rows)
          setErr('')
        })
        .catch((e) => setErr(e.message || 'Could not load the student list.'))
        .finally(() => setLoadingList(false))
    }, 180)
    return () => clearTimeout(t)
  }, [semester, branch, q])

  const pick = async (id) => {
    setErr('')
    try {
      setPicked(await api(`/api/auth/roster/${id}`))
    } catch (e) {
      setErr(e.message)
    }
  }

  const submit = async (e) => {
    e.preventDefault()
    if (!picked) return setErr('Select your USN from the list first')
    if (!verified) return setErr('Verify your email with the OTP first')
    if (password !== confirm) return setErr('Passwords do not match')
    setBusy(true)
    setErr('')
    try {
      await registerStudent({
        roster_id: picked.id,
        otp,
        password,
        confirm_password: confirm,
        consent_accepted: consent,
        ai_enabled: true,
      })
      toast('Account created! Subjects auto-loaded.')
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  const visibleResults = showAllRows || results.length <= 220 ? results : results.slice(0, 220)

  return (
    <form className="grid gap-3" onSubmit={submit}>
      {err && <div className="alert text-sm font-semibold mb-0">{err}</div>}

      <div className="grid sm:grid-cols-2 gap-3">
        <label className="grid gap-1 text-sm font-semibold">
          Semester
          <select value={semester} onChange={(e) => setSemester(e.target.value)}>
            <option value="">All Semesters</option>
            {semesters.map((o) => (
              <option key={o.semester} value={o.semester}>
                Sem {o.semester} ({o.batch_year} Batch)
              </option>
            ))}
          </select>
        </label>

        <label className="grid gap-1 text-sm font-semibold">
          Search USN or Name
          <input
            type="text"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            placeholder="e.g. 4CB23CS001 or name"
          />
        </label>
      </div>

      <div className="grid gap-1.5">
        <div className="flex items-center justify-between text-xs font-semibold mut">
          <span>Branch</span>
          <span>{loadingList ? 'Loading...' : `${results.length} found`}</span>
        </div>
        <div className="branch-pills">
          <button
            type="button"
            className={`branch-pill ${branch === 'ALL' ? 'on' : ''}`}
            onClick={() => setBranch('ALL')}
          >
            All
          </button>
          {allBranches.map((b) => {
            const cnt = activeBranchCounts[b] || 0
            return (
              <button
                key={b}
                type="button"
                className={`branch-pill ${branch === b ? 'on' : ''} ${cnt === 0 ? 'empty' : ''}`}
                onClick={() => setBranch(b)}
              >
                {BRANCH_LABELS[b] || b}
              </button>
            )
          })}
        </div>
      </div>

      {sem3MissingBranch && (
        <div className="ai text-xs mt-0">
          Sem 3 (2025 Batch) only has CSE in the uploaded files.{' '}
          <button type="button" className="underline font-bold" onClick={() => setSemester('')}>
            Show all semesters
          </button>{' '}
          or pick Sem 5 / Sem 7 for {branch}.
        </div>
      )}

      <div className="roster-list">
        {!loadingList && !results.length && (
          <div className="p-3 text-sm mut">No matching students.</div>
        )}
        {visibleResults.map((r) => (
          <button
            type="button"
            key={r.id}
            disabled={r.registered}
            onClick={() => pick(r.id)}
            className={`roster-row ${picked?.id === r.id ? 'picked' : ''}`}
          >
            <span className="min-w-0 truncate">
              <b>{r.usn}</b> — {r.name}
              {r.registered && ' (already registered)'}
            </span>
            <span className="flex items-center gap-1 flex-none">
              <span className="chip" style={{ transform: 'none' }}>{r.branch}</span>
              <span className="chip warn" style={{ transform: 'none' }}>Sem {r.semester}</span>
            </span>
          </button>
        ))}
        {!showAllRows && results.length > 220 && (
          <button
            type="button"
            className="w-full py-2 text-xs font-bold underline"
            onClick={() => setShowAllRows(true)}
          >
            Show all {results.length} students
          </button>
        )}
      </div>

      {picked && (
        <div className="grid gap-3 p-3 rounded-lg border-2 border-[var(--bd)] bg-[var(--bg)]">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <span className="text-xs font-semibold mut">Your details</span>
            <span className="chip ok" style={{ transform: 'none' }}>
              {picked.branch} · Sem {picked.semester}
            </span>
          </div>
          <div className="grid sm:grid-cols-2 gap-2">
            <label className="grid gap-1 text-xs font-semibold">
              Name
              <input type="text" readOnly value={picked.name} />
            </label>
            <label className="grid gap-1 text-xs font-semibold">
              USN
              <input type="text" readOnly value={picked.usn} />
            </label>
            <label className="grid gap-1 text-xs font-semibold">
              Phone number
              <input type="text" readOnly value={picked.phone} />
            </label>
            <label className="grid gap-1 text-xs font-semibold">
              Email (used for login)
              <input type="text" readOnly value={picked.email} />
            </label>
          </div>
        </div>
      )}

      {picked && (
        <>
          <OtpBox
            sendPath="/api/auth/student/send-otp"
            verifyPath="/api/auth/student/verify-otp"
            verified={verified}
            setVerified={setVerified}
            sendBody={{ roster_id: picked.id }}
            otp={otp}
            setOtp={setOtp}
            resetKey={picked.id}
          />
          {verified && (
            <>
              <PasswordFields password={password} setPassword={setPassword} confirm={confirm} setConfirm={setConfirm} />
              <div className="ai text-xs mt-0">{meta.consent_text}</div>
              <label className="flex items-center gap-2 text-sm font-semibold">
                <input type="checkbox" className="w-4 h-4" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
                I understand the consent note
              </label>
              <button className="btn" disabled={busy}>
                {busy ? 'Creating...' : 'Create student account'}
              </button>
            </>
          )}
        </>
      )}

      <div className="mt-2 pt-3 border-t-2 border-dashed border-[var(--ln)] flex items-center justify-between gap-2 flex-wrap">
        <span className="text-sm mut">Already registered?</span>
        <button type="button" className="btn g s" onClick={onSwitchLogin}>
          Back to Login
        </button>
      </div>
    </form>
  )
}

function AdminRegisterForm({ onRegistered }) {
  const { registerAdmin, toast } = useApp()
  const [info, setInfo] = useState(null)
  const [otp, setOtp] = useState('')
  const [verified, setVerified] = useState(false)
  const [password, setPassword] = useState('')
  const [confirm, setConfirm] = useState('')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  useEffect(() => {
    api('/api/auth/admin/prefill')
      .then(setInfo)
      .catch(() => setErr('Could not reach the backend.'))
  }, [])

  const submit = async (e) => {
    e.preventDefault()
    if (!verified) return setErr('Verify the email with the OTP first')
    if (password !== confirm) return setErr('Passwords do not match')
    setBusy(true)
    setErr('')
    try {
      await registerAdmin({
        otp,
        name: info.name,
        email: info.email,
        phone: info.phone,
        password,
        confirm_password: confirm,
      })
      toast('Admin account created!')
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  if (!info) return <div className="alert text-sm font-semibold mb-0">{err || 'Loading...'}</div>
  if (info.registered) {
    return (
      <div className="grid gap-3">
        <div className="alert text-sm font-semibold mb-0">
          The admin account is already registered.
        </div>
        <button type="button" className="btn" onClick={onRegistered}>
          Back to Admin Login
        </button>
      </div>
    )
  }

  return (
    <form className="grid gap-3" onSubmit={submit}>
      {err && <div className="alert text-sm font-semibold mb-0">{err}</div>}
      <label className="grid gap-1 text-sm font-semibold">
        Admin name
        <input type="text" readOnly value={info.name} />
      </label>
      <label className="grid gap-1 text-sm font-semibold">
        Email
        <input type="text" readOnly value={info.email} />
      </label>
      <label className="grid gap-1 text-sm font-semibold">
        Phone number
        <input type="text" readOnly value={info.phone} />
      </label>
      <OtpBox
        sendPath="/api/auth/admin/send-otp"
        verifyPath="/api/auth/admin/verify-otp"
        sendBody={{}}
        otp={otp}
        setOtp={setOtp}
        verified={verified}
        setVerified={setVerified}
        resetKey="admin"
      />
      {verified && (
        <>
          <PasswordFields password={password} setPassword={setPassword} confirm={confirm} setConfirm={setConfirm} />
          <button className="btn" disabled={busy}>
            {busy ? 'Creating...' : 'Create admin account'}
          </button>
        </>
      )}

      <div className="mt-2 pt-3 border-t-2 border-dashed border-[var(--ln)] flex items-center justify-between gap-2 flex-wrap">
        <span className="text-sm mut">Already registered?</span>
        <button type="button" className="btn g s" onClick={onRegistered}>
          Back to Login
        </button>
      </div>
    </form>
  )
}

const MODE_TITLE = { login: 'Login', register: 'Register', forgot: 'Forgot Password' }

export function AuthPage() {
  const [portal, setPortal] = useState('student')
  const [mode, setMode] = useState('login')
  const [rosterMeta, setRosterMeta] = useState({ total_students: 0, all_branches: [], branch_totals: {}, semesters: [] })
  const { theme, setTheme, toastMsg } = useApp()

  useEffect(() => {
    api('/api/auth/roster/options')
      .then(setRosterMeta)
      .catch(() => { })
  }, [])

  const selectPortal = (next) => {
    setPortal(next)
    setMode('login')
  }

  return (
    <div className="min-h-screen">
      <div className="auth-shell">
        <div className="auth-head">
          <button type="button" className="pill auth-theme" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? 'Light' : 'Dark'}
          </button>
          <div className="auth-brand">
            <img src={logoMark} alt="" className="auth-brand-logo" />
            <span>Lakshya AI</span>
          </div>
          <h1 className="auth-title">{portal === 'admin' ? 'Admin' : 'Student'} {MODE_TITLE[mode]}</h1>
        </div>

        {/* One row, 2 columns: Student and Admin */}
        <div className="portal-row">
          <button
            type="button"
            className={`portal-btn stu ${portal === 'student' ? 'on' : ''}`}
            onClick={() => selectPortal('student')}
          >
            Student
          </button>
          <button
            type="button"
            className={`portal-btn adm ${portal === 'admin' ? 'on' : ''}`}
            onClick={() => selectPortal('admin')}
          >
            Admin
          </button>
        </div>

        <div className="card lift" style={{ maxWidth: mode === 'register' && portal === 'student' ? 720 : 520, margin: '0 auto' }}>
          <div className="flex items-center justify-between gap-2 mb-4">
            <h2 className="text-2xl mb-0">
              {portal === 'admin' ? 'Admin' : 'Student'} {MODE_TITLE[mode]}
            </h2>
            <span className={`chip ${portal === 'admin' ? 'car' : 'ok'}`}>
              {portal === 'admin' ? 'Admin' : 'Student'}
            </span>
          </div>

          {mode === 'login' && (
            <LoginForm key={portal} portal={portal} onGoRegister={() => setMode('register')} onForgot={() => setMode('forgot')} />
          )}
          {mode === 'forgot' && <ForgotPasswordForm key={portal} portal={portal} onDone={() => setMode('login')} />}
          {mode === 'register' && portal === 'student' && (
            <StudentRegisterForm rosterMeta={rosterMeta} onSwitchLogin={() => setMode('login')} />
          )}
          {mode === 'register' && portal === 'admin' && (
            <AdminRegisterForm onRegistered={() => setMode('login')} />
          )}
        </div>
      </div>
      {toastMsg && <div className="toast">{toastMsg}</div>}
    </div>
  )
}