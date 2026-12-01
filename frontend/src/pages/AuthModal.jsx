import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'

export function AuthModal({ onClose }) {
  const { user, meta, logout, refreshMe, toast } = useApp()
  const navigate = useNavigate()
  const [tab, setTab] = useState(user?.role === 'student' ? 'profile' : 'account')
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const p = user?.profile || {}
  const [profForm, setProfForm] = useState({
    scheme_id: p.scheme_id || '',
    branch_id: p.branch_id || '',
    semester: p.semester || 4,
    preferred_language: p.preferred_language || 'English',
    keep_tech_terms_english: p.keep_tech_terms_english ?? true,
    weekly_study_hours: p.weekly_study_hours || 24,
    placement_mode: p.placement_mode || 'both',
    career_goal_ids: p.career_goal_ids?.length ? p.career_goal_ids : p.career_goal_id ? [p.career_goal_id] : [],
    target_package_lpa: p.target_package_lpa ?? '',
  })

  const toggleGoal = (gid) => {
    setProfForm((f) => ({
      ...f,
      career_goal_ids: f.career_goal_ids.includes(gid)
        ? f.career_goal_ids.filter((id) => id !== gid)
        : [...f.career_goal_ids, gid],
    }))
  }

  const saveProfile = async (e) => {
    e.preventDefault()
    setBusy(true)
    try {
      await api('/api/auth/profile', {
        method: 'PUT',
        body: {
          scheme_id: profForm.scheme_id ? Number(profForm.scheme_id) : null,
          branch_id: profForm.branch_id ? Number(profForm.branch_id) : null,
          semester: Number(profForm.semester),
          preferred_language: profForm.preferred_language,
          keep_tech_terms_english: profForm.keep_tech_terms_english,
          weekly_study_hours: Number(profForm.weekly_study_hours),
          placement_mode: profForm.placement_mode,
          career_goal_ids: profForm.career_goal_ids,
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
        {user?.role === 'student' && (
          <button type="button" className={tab === 'profile' ? 'on' : ''} onClick={() => setTab('profile')}>
            My profile &amp; data
          </button>
        )}
        <button type="button" className={tab === 'account' ? 'on' : ''} onClick={() => setTab('account')}>
          Account
        </button>
      </div>

      {err && <div className="alert text-sm font-semibold">{err}</div>}

      {tab === 'account' && (
        <div className="grid gap-3 text-sm">
          <div><b>{user?.name}</b> ({user?.role})</div>
          <div className="mut">{user?.email}{user?.phone ? ` · ${user.phone}` : ''}{user?.usn ? ` · ${user.usn}` : ''}</div>
          <div>
            <button type="button" className="btn r" onClick={() => { logout(); onClose() }}>
              Sign out
            </button>
          </div>
        </div>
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
              Placement mode
              <select value={profForm.placement_mode} onChange={(e) => setProfForm({ ...profForm, placement_mode: e.target.value })}>
                <option value="both">Both on-campus &amp; off-campus</option>
                <option value="on-campus">On-campus only</option>
                <option value="off-campus">Off-campus only</option>
              </select>
            </label>
            <label className="grid gap-1 text-sm font-semibold">
              Target package (LPA)
              <input type="number" step="0.5" min={0} value={profForm.target_package_lpa} onChange={(e) => setProfForm({ ...profForm, target_package_lpa: e.target.value })} />
            </label>
          </div>

          <div className="grid gap-1.5">
            <span className="text-sm font-semibold">Career goals ({profForm.career_goal_ids.length} selected)</span>
            <div className="pill-box">
              {meta.goals.map((g) => {
                const active = profForm.career_goal_ids.includes(g.id)
                return (
                  <button
                    key={g.id}
                    type="button"
                    className={`branch-pill ${active ? 'on' : ''}`}
                    onClick={() => toggleGoal(g.id)}
                  >
                    {active ? '✓ ' : '+ '}
                    {g.name}
                  </button>
                )
              })}
            </div>
          </div>

          <div className="flex flex-wrap justify-between gap-2 mt-2">
            <div className="flex flex-wrap gap-2">
              <button className="btn" disabled={busy}>Save profile</button>
              <button
                type="button"
                className="btn g"
                onClick={() => {
                  onClose()
                  navigate('/onboarding')
                }}
              >
                Edit Skills, Timetable &amp; Calendar
              </button>
            </div>
            <button type="button" className="btn r" onClick={deleteAccount}>
              Delete my account &amp; data
            </button>
          </div>
        </form>
      )}
    </div>
  )
}
