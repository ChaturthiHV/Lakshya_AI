import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'

const field = 'grid gap-1 text-sm font-semibold'

function accountFormFrom(user) {
  return { name: user?.name || '', phone: user?.phone || '' }
}

function academicFormFrom(p = {}) {
  return {
    scheme_id: p.scheme_id || '',
    branch_id: p.branch_id || '',
    semester: p.semester || 1,
    section: p.section || '',
    lab_batch: p.lab_batch || '',
    cgpa: p.cgpa ?? '',
    backlogs: p.backlogs ?? 0,
    preferred_language: p.preferred_language || 'English',
    keep_tech_terms_english: p.keep_tech_terms_english ?? true,
    weekly_study_hours: p.weekly_study_hours || 24,
    placement_mode: p.placement_mode || 'both',
    career_goal_ids: p.career_goal_ids?.length ? p.career_goal_ids : p.career_goal_id ? [p.career_goal_id] : [],
    target_package_lpa: p.target_package_lpa ?? '',
  }
}

export function ProfilePage() {
  const { user, meta, logout, refreshMe, toast } = useApp()
  const navigate = useNavigate()
  const isStudent = user?.role === 'student'

  const [account, setAccount] = useState(accountFormFrom(user))
  const [acad, setAcad] = useState(academicFormFrom(user?.profile || {}))
  const [pw, setPw] = useState({ current_password: '', new_password: '', confirm_password: '' })
  const [busy, setBusy] = useState('')
  const [err, setErr] = useState('')

  // Reload the form whenever the saved user changes (after a save or a fresh sign-in).
  useEffect(() => {
    setAccount(accountFormFrom(user))
    setAcad(academicFormFrom(user?.profile || {}))
  }, [user])

  const dirtyAccount = account.name !== (user?.name || '') || account.phone !== (user?.phone || '')

  const run = async (key, fn, okMsg) => {
    setBusy(key)
    setErr('')
    try {
      await fn()
      toast(okMsg)
    } catch (ex) {
      setErr(ex.message || 'Something went wrong')
    } finally {
      setBusy('')
    }
  }

  const saveAccount = (e) => {
    e.preventDefault()
    return run(
      'account',
      async () => {
        await api('/api/auth/account', { method: 'PUT', body: { name: account.name, phone: account.phone } })
        await refreshMe()
      },
      'Profile saved',
    )
  }

  const saveAcademic = (e) => {
    e.preventDefault()
    return run(
      'acad',
      async () => {
        await api('/api/auth/profile', {
          method: 'PUT',
          body: {
            scheme_id: acad.scheme_id ? Number(acad.scheme_id) : null,
            branch_id: acad.branch_id ? Number(acad.branch_id) : null,
            semester: Number(acad.semester),
            section: acad.section.trim() || null,
            lab_batch: acad.lab_batch.trim() || null,
            cgpa: acad.cgpa === '' ? null : Number(acad.cgpa),
            backlogs: acad.backlogs === '' ? 0 : Number(acad.backlogs),
            preferred_language: acad.preferred_language,
            keep_tech_terms_english: acad.keep_tech_terms_english,
            weekly_study_hours: Number(acad.weekly_study_hours),
            placement_mode: acad.placement_mode,
            career_goal_ids: acad.career_goal_ids,
            target_package_lpa: acad.target_package_lpa === '' ? null : Number(acad.target_package_lpa),
          },
        })
        await refreshMe()
      },
      'Academic details saved',
    )
  }

  const savePassword = (e) => {
    e.preventDefault()
    if (pw.new_password !== pw.confirm_password) {
      setErr('New passwords do not match')
      return
    }
    return run(
      'pw',
      async () => {
        await api('/api/auth/password', { method: 'PUT', body: pw })
        setPw({ current_password: '', new_password: '', confirm_password: '' })
      },
      'Password changed',
    )
  }

  const deleteAccount = async () => {
    if (!confirm('Delete your account and study data? Your name, USN and contact details stay in the college list, so you can register again later with a new password.')) return
    try {
      await api('/api/auth/account', { method: 'DELETE' })
      logout()
    } catch (ex) {
      setErr(ex.message)
    }
  }

  const toggleGoal = (gid) =>
    setAcad((f) => ({
      ...f,
      career_goal_ids: f.career_goal_ids.includes(gid) ? f.career_goal_ids.filter((id) => id !== gid) : [...f.career_goal_ids, gid],
    }))

  if (!user) return null
  const branchesForScheme = (meta.branches || []).filter((b) => !acad.scheme_id || b.scheme_id === Number(acad.scheme_id))
  const initials = (user.name || '?').split(' ').map((w) => w[0]).slice(0, 2).join('').toUpperCase()

  return (
    <div className="grid gap-6">
      {err && <div className="alert text-sm font-semibold">{err}</div>}

      <section className="card">
        <div className="flex flex-wrap items-center gap-4 mb-4">
          <div
            aria-hidden
            style={{
              width: 56, height: 56, borderRadius: '50%', display: 'grid', placeItems: 'center',
              fontWeight: 800, fontSize: 20, background: 'var(--accent, #6366f1)', color: '#fff',
            }}
          >
            {initials}
          </div>
          <div>
            <h3 className="mb-0">{user.name}</h3>
            <small className="mut">
              {isStudent ? 'Student' : user.role === 'super_admin' ? 'Super admin' : 'Admin'} · {user.email}
              {user.usn ? ` · ${user.usn}` : ''}
            </small>
          </div>
        </div>

        <form className="grid gap-3" onSubmit={saveAccount}>
          <div className="grid sm:grid-cols-2 gap-3">
            <label className={field}>
              Full name
              <input type="text" required minLength={2} maxLength={120} value={account.name} onChange={(e) => setAccount({ ...account, name: e.target.value })} />
            </label>
            <label className={field}>
              Phone
              <input type="tel" inputMode="numeric" placeholder="10-digit mobile number" value={account.phone} onChange={(e) => setAccount({ ...account, phone: e.target.value })} />
            </label>
            <label className={field}>
              Email (sign-in ID)
              <input type="email" value={user.email || ''} disabled />
            </label>
            {isStudent && (
              <label className={field}>
                USN
                <input type="text" value={user.usn || 'Not available'} disabled />
              </label>
            )}
          </div>
          <div>
            <button className="btn" disabled={busy === 'account' || !dirtyAccount}>
              {busy === 'account' ? 'Saving…' : 'Save'}
            </button>
          </div>
        </form>
      </section>

      {isStudent && (
        <section className="card">
          <h3>Academic &amp; study details</h3>
          <form className="grid gap-3" onSubmit={saveAcademic}>
            <div className="grid sm:grid-cols-2 gap-3">
              <label className={field}>
                Scheme
                <select value={acad.scheme_id} onChange={(e) => setAcad({ ...acad, scheme_id: e.target.value, branch_id: '' })}>
                  <option value="">Select scheme</option>
                  {(meta.schemes || []).map((s) => (
                    <option key={s.id} value={s.id}>{s.name} ({s.kind})</option>
                  ))}
                </select>
              </label>
              <label className={field}>
                Branch / department
                <select value={acad.branch_id} onChange={(e) => setAcad({ ...acad, branch_id: e.target.value })}>
                  <option value="">Select branch</option>
                  {branchesForScheme.map((b) => (
                    <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
                  ))}
                </select>
              </label>
              <label className={field}>
                Semester (1-8)
                <input type="number" min={1} max={8} value={acad.semester} onChange={(e) => setAcad({ ...acad, semester: e.target.value })} />
              </label>
              <label className={field}>
                Section
                <input type="text" maxLength={10} placeholder="e.g. A" value={acad.section} onChange={(e) => setAcad({ ...acad, section: e.target.value })} />
              </label>
              <label className={field}>
                Lab batch
                <input type="text" maxLength={10} placeholder="e.g. B1" value={acad.lab_batch} onChange={(e) => setAcad({ ...acad, lab_batch: e.target.value })} />
              </label>
              <label className={field}>
                CGPA
                <input type="number" step="0.01" min={0} max={10} value={acad.cgpa} onChange={(e) => setAcad({ ...acad, cgpa: e.target.value })} />
              </label>
              <label className={field}>
                Active backlogs
                <input type="number" min={0} max={30} value={acad.backlogs} onChange={(e) => setAcad({ ...acad, backlogs: e.target.value })} />
              </label>
              <label className={field}>
                Weekly study hours
                <input type="number" min={1} max={80} value={acad.weekly_study_hours} onChange={(e) => setAcad({ ...acad, weekly_study_hours: e.target.value })} />
              </label>
              <label className={field}>
                Preferred language
                <select value={acad.preferred_language} onChange={(e) => setAcad({ ...acad, preferred_language: e.target.value })}>
                  {(meta.languages?.length ? meta.languages : ['English', 'Kannada', 'Hindi']).map((l) => (
                    <option key={l}>{l}</option>
                  ))}
                </select>
              </label>
              <label className={field}>
                Placement mode
                <select value={acad.placement_mode} onChange={(e) => setAcad({ ...acad, placement_mode: e.target.value })}>
                  <option value="both">Both on-campus &amp; off-campus</option>
                  <option value="on-campus">On-campus only</option>
                  <option value="off-campus">Off-campus only</option>
                </select>
              </label>
              <label className={field}>
                Target package (LPA)
                <input type="number" step="0.5" min={0} value={acad.target_package_lpa} onChange={(e) => setAcad({ ...acad, target_package_lpa: e.target.value })} />
              </label>
              <label className="flex items-center gap-2 text-sm font-semibold sm:self-end">
                <input
                  type="checkbox"
                  checked={acad.keep_tech_terms_english}
                  onChange={(e) => setAcad({ ...acad, keep_tech_terms_english: e.target.checked })}
                />
                Keep technical terms in English when translating
              </label>
            </div>

            <div className="grid gap-1.5">
              <span className="text-sm font-semibold">Career goals ({acad.career_goal_ids.length} selected)</span>
              <div className="pill-box">
                {(meta.goals || []).map((g) => {
                  const active = acad.career_goal_ids.includes(g.id)
                  return (
                    <button key={g.id} type="button" className={`branch-pill ${active ? 'on' : ''}`} onClick={() => toggleGoal(g.id)}>
                      {active ? '✓ ' : '+ '}
                      {g.name}
                    </button>
                  )
                })}
              </div>
            </div>

            <div className="flex flex-wrap gap-2">
              <button className="btn" disabled={busy === 'acad'}>
                {busy === 'acad' ? 'Saving…' : 'Save academic details'}
              </button>
              <button type="button" className="btn g" onClick={() => navigate('/onboarding')}>
                Edit skills, timetable &amp; calendar
              </button>
            </div>
          </form>
        </section>
      )}

      <section className="card">
        <h3>Change password</h3>
        <form className="grid gap-3" onSubmit={savePassword}>
          <div className="grid sm:grid-cols-3 gap-3">
            <label className={field}>
              Current password
              <input type="password" autoComplete="current-password" required value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} />
            </label>
            <label className={field}>
              New password (min 8)
              <input type="password" autoComplete="new-password" required minLength={8} value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} />
            </label>
            <label className={field}>
              Confirm new password
              <input type="password" autoComplete="new-password" required minLength={8} value={pw.confirm_password} onChange={(e) => setPw({ ...pw, confirm_password: e.target.value })} />
            </label>
          </div>
          <div>
            <button className="btn" disabled={busy === 'pw'}>
              {busy === 'pw' ? 'Updating…' : 'Update password'}
            </button>
          </div>
        </form>
      </section>

      <section className="card flex flex-wrap justify-between items-center gap-3">
        <button type="button" className="btn r" onClick={logout}>
          Sign out
        </button>
        {isStudent && (
          <button type="button" className="btn r" onClick={deleteAccount}>
            Delete my account &amp; data
          </button>
        )}
      </section>
    </div>
  )
}
