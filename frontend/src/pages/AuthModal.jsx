import { useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'

export function AuthModal({ onClose }) {
  const { user, meta, login, register, logout, refreshMe, toast } = useApp()
  const [tab, setTab] = useState(user ? 'profile' : 'login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [name, setName] = useState('')
  const [consent, setConsent] = useState(true)
  const [aiOn, setAiOn] = useState(true)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const p = user?.profile || {}
  const [profForm, setProfForm] = useState({
    scheme_id: p.scheme_id || '',
    college_id: p.college_id || '',
    branch_id: p.branch_id || '',
    semester: p.semester || 4,
    section: p.section || 'A',
    preferred_language: p.preferred_language || 'English',
    keep_tech_terms_english: p.keep_tech_terms_english ?? true,
    weekly_study_hours: p.weekly_study_hours || 24,
    cgpa: p.cgpa ?? '',
    backlogs: p.backlogs ?? '',
    placement_mode: p.placement_mode || 'both',
    career_goal_id: p.career_goal_id || '',
    career_goal_text: '',
    target_package_lpa: p.target_package_lpa ?? '',
  })

  const quickDemo = async (demoEmail, demoPass) => {
    setBusy(true)
    setErr('')
    try {
      await login(demoEmail, demoPass)
      toast(`Signed in as ${demoEmail}`)
      onClose()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  const handleLogin = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await login(email, password)
      toast('Signed in!')
      onClose()
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  const handleRegister = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      await register({
        email,
        name,
        password,
        consent_accepted: consent,
        ai_enabled: aiOn,
      })
      toast('Account created! Subjects auto-loaded.')
      onClose()
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  const saveProfile = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/api/auth/profile', {
        method: 'PUT',
        body: {
          ...profForm,
          scheme_id: profForm.scheme_id ? Number(profForm.scheme_id) : null,
          college_id: profForm.college_id ? Number(profForm.college_id) : null,
          branch_id: profForm.branch_id ? Number(profForm.branch_id) : null,
          semester: Number(profForm.semester),
          weekly_study_hours: Number(profForm.weekly_study_hours),
          cgpa: profForm.cgpa === '' ? null : Number(profForm.cgpa),
          backlogs: profForm.backlogs === '' ? null : Number(profForm.backlogs),
          career_goal_id: profForm.career_goal_id ? Number(profForm.career_goal_id) : null,
          target_package_lpa: profForm.target_package_lpa === '' ? null : Number(profForm.target_package_lpa),
        },
      })
      await refreshMe()
      toast('Profile saved')
      onClose()
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  const deleteAccount = async () => {
    if (!confirm('Delete your account and all student data permanently?')) return
    await api('/api/auth/account', { method: 'DELETE' })
    logout()
    onClose()
  }

  return (
    <div className="grid gap-4">
      <div className="tabs mb-0">
        {!user && (
          <>
            <button type="button" className={tab === 'login' ? 'on' : ''} onClick={() => setTab('login')}>
              Sign in
            </button>
            <button type="button" className={tab === 'register' ? 'on' : ''} onClick={() => setTab('register')}>
              Student sign up
            </button>
          </>
        )}
        {user && (
          <>
            <button type="button" className={tab === 'profile' ? 'on' : ''} onClick={() => setTab('profile')}>
              My profile & data
            </button>
            <button type="button" className={tab === 'login' ? 'on' : ''} onClick={() => setTab('login')}>
              Switch account
            </button>
          </>
        )}
      </div>

      {err && <div className="alert text-sm font-semibold">{err}</div>}

      <div className="p-3 rounded-lg border-2 border-[var(--bd)] bg-[var(--bg)]">
        <div className="text-xs font-semibold mut mb-2">One-click demo accounts (seeded in DB):</div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn s" disabled={busy} onClick={() => quickDemo('ananya@lakshya.edu', 'Student@123')}>
            Ananya (Student)
          </button>
          <button type="button" className="btn s g" disabled={busy} onClick={() => quickDemo('admin@lakshya.edu', 'Admin@123')}>
            RVIT College Admin
          </button>
          <button type="button" className="btn s g" disabled={busy} onClick={() => quickDemo('superadmin@lakshya.edu', 'Admin@123')}>
            Super Admin
          </button>
        </div>
      </div>

      {tab === 'login' && (
        <form className="grid gap-3" onSubmit={handleLogin}>
          <label className="grid gap-1 text-sm font-semibold">
            Email
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} placeholder="ananya@lakshya.edu" />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Password
            <input type="password" required value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <div className="flex gap-2">
            <button className="btn" disabled={busy}>Sign in</button>
            {user && (
              <button type="button" className="btn r" onClick={() => { logout(); onClose() }}>
                Sign out
              </button>
            )}
          </div>
        </form>
      )}

      {tab === 'register' && (
        <form className="grid gap-3" onSubmit={handleRegister}>
          <label className="grid gap-1 text-sm font-semibold">
            Full name
            <input type="text" required value={name} onChange={(e) => setName(e.target.value)} placeholder="Ananya Sharma" />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Email
            <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Password (min 6 chars)
            <input type="password" required minLength={6} value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <div className="ai text-xs">{meta.consent_text}</div>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input type="checkbox" className="w-4 h-4" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            I understand the consent note (pseudonym ID only sent to Gemini)
          </label>
          <label className="flex items-center gap-2 text-sm font-semibold">
            <input type="checkbox" className="w-4 h-4" checked={aiOn} onChange={(e) => setAiOn(e.target.checked)} />
            Enable AI explanations, quizzes, translation & copilot
          </label>
          <button className="btn" disabled={busy}>Create student account</button>
        </form>
      )}

      {tab === 'profile' && user?.role === 'student' && (
        <form className="grid gap-3" onSubmit={saveProfile}>
          <div className="grid sm:grid-cols-2 gap-3">
            <label className="grid gap-1 text-sm font-semibold">
              Scheme
              <select value={profForm.scheme_id} onChange={(e) => setProfForm({ ...profForm, scheme_id: e.target.value })}>
                <option value="">Select scheme</option>
                {meta.schemes.map((s) => (
                  <option key={s.id} value={s.id}>{s.name} ({s.kind})</option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              College
              <select value={profForm.college_id} onChange={(e) => setProfForm({ ...profForm, college_id: e.target.value })}>
                <option value="">Select college</option>
                {meta.colleges.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Branch
              <select value={profForm.branch_id} onChange={(e) => setProfForm({ ...profForm, branch_id: e.target.value })}>
                <option value="">Select branch</option>
                {meta.branches.map((b) => (
                  <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Semester (1-8)
              <input type="number" min={1} max={8} value={profForm.semester} onChange={(e) => setProfForm({ ...profForm, semester: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Preferred language
              <select value={profForm.preferred_language} onChange={(e) => setProfForm({ ...profForm, preferred_language: e.target.value })}>
                {(meta.languages || ['English', 'Kannada', 'Hindi']).map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Weekly study hours
              <input type="number" min={1} max={80} value={profForm.weekly_study_hours} onChange={(e) => setProfForm({ ...profForm, weekly_study_hours: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              CGPA (optional, used only for eligibility)
              <input type="number" step="0.1" min={0} max={10} value={profForm.cgpa} onChange={(e) => setProfForm({ ...profForm, cgpa: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Active backlogs (optional)
              <input type="number" min={0} max={20} value={profForm.backlogs} onChange={(e) => setProfForm({ ...profForm, backlogs: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Career goal
              <select value={profForm.career_goal_id} onChange={(e) => setProfForm({ ...profForm, career_goal_id: e.target.value })}>
                <option value="">Pick a goal</option>
                {meta.goals.map((g) => (
                  <option key={g.id} value={g.id}>{g.name}</option>
                ))}
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Or type a goal (RapidFuzz maps it)
              <input type="text" placeholder="e.g., Data analyst" value={profForm.career_goal_text} onChange={(e) => setProfForm({ ...profForm, career_goal_text: e.target.value })} />
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Placement mode
              <select value={profForm.placement_mode} onChange={(e) => setProfForm({ ...profForm, placement_mode: e.target.value })}>
                <option value="both">Both on-campus & off-campus</option>
                <option value="on-campus">On-campus only</option>
                <option value="off-campus">Off-campus only</option>
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Target package (LPA)
              <input type="number" step="0.5" min={0} value={profForm.target_package_lpa} onChange={(e) => setProfForm({ ...profForm, target_package_lpa: e.target.value })} />
            </label>
          </div>
          <div className="flex flex-wrap justify-between gap-2 mt-2">
            <button className="btn" disabled={busy}>Save profile</button>
            <button type="button" className="btn r" onClick={deleteAccount}>
              Delete my account & data
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
