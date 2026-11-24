import { useEffect, useState } from 'react'
import { getBranches, getCareerGoals } from '../../api/academics/careerGoals'
import { getSkillCatalog } from '../../api/academics/skillGap'
import { saveConsent } from '../../api/student/auth'
import { getProfile, getSkillLevels, updateProfile } from '../../api/student/profile'
import ChipPicker, { INTEREST_OPTIONS } from '../../components/student/ChipPicker'
import LevelBadge from '../../components/student/LevelBadge'
import Alert from '../../components/ui/Alert'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import useAuth from '../../hooks/useAuth'
import NextStep from '../../components/student/NextStep'

export default function ProfilePage() {
  const { refresh } = useAuth()
  const profile = useAsync(getProfile, [])
  const branches = useAsync(getBranches, [])
  const levels = useAsync(getSkillLevels, [])
  const skills = useAsync(getSkillCatalog, [])
  const [v, setV] = useState(null)
  const [msg, setMsg] = useState(null)
  const [busy, setBusy] = useState(false)
  const goals = useAsync(() => (v?.branch ? getCareerGoals(v.branch) : []), [v?.branch])

  useEffect(() => {
    if (profile.data) {
      const p = profile.data
      setV({
        branch: p.branch || '',
        semester: p.semester || '',
        interests: p.interests || [],
        weekly_hours: p.weekly_hours ?? '',
        career_goal_ids: p.career_goal_ids?.length ? p.career_goal_ids : p.career_goal_id ? [p.career_goal_id] : [],
        skill_ids: p.skill_ids || [],
      })
    }
  }, [profile.data])

  const set = (k) => (e) => setV((p) => ({ ...p, [k]: e.target.value }))

  async function save(e) {
    e.preventDefault()
    setBusy(true)
    setMsg(null)
    try {
      await updateProfile({
        branch: v.branch || null,
        semester: v.semester ? Number(v.semester) : null,
        interests: v.interests,
        weekly_hours: v.weekly_hours === '' ? null : Number(v.weekly_hours),
        career_goal_ids: v.career_goal_ids,
        skill_ids: v.skill_ids,
      })
      setMsg({ tone: 'success', text: 'Profile saved.' })
      levels.reload()
    } catch (err) {
      setMsg({ tone: 'error', text: err.message })
    } finally {
      setBusy(false)
    }
  }

  async function changeGemini(allowed) {
    try {
      await saveConsent(allowed)
      await refresh()
      profile.reload()
      setMsg({
        tone: 'success',
        text: allowed ? 'Gemini assistance is on.' : 'Gemini assistance is off. The planner still works.',
      })
    } catch (err) {
      setMsg({ tone: 'error', text: err.message })
    }
  }

  if (profile.loading || !v) return <Spinner />
  if (profile.error) return <Alert tone="error">{profile.error.message}</Alert>

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Your profile</h1>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <Card>
        <form onSubmit={save} className="grid gap-4 sm:grid-cols-2">
          <Field
            as="select"
            id="branch"
            label="Branch"
            value={v.branch}
            onChange={(e) => setV((p) => ({ ...p, branch: e.target.value, career_goal_ids: [] }))}
          >
            <option value="">Select branch</option>
            {branches.data?.map((b) => (
              <option key={b.code} value={b.code} disabled={b.supported === false}>
                {b.name}
                {b.supported === false ? ' (data not ready)' : ''}
              </option>
            ))}
          </Field>
          <Field as="select" id="semester" label="Semester" value={v.semester} onChange={set('semester')}>
            <option value="">Select semester</option>
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </Field>
          <Field
            id="hours"
            type="number"
            min="0"
            max="168"
            step="0.5"
            label="Weekly study hours"
            value={v.weekly_hours}
            onChange={set('weekly_hours')}
          />
          <div className="sm:col-span-2">
            <p className="text-[12.5px] font-semibold text-ink">Career goals (up to 3, the first is your main goal)</p>
            <div className="mt-2">
              {!v.branch ? (
                <p className="text-[13px] text-ink/60">Select a branch first.</p>
              ) : goals.loading ? (
                <Spinner />
              ) : !goals.data?.length ? (
                <p className="text-[13px] text-ink/60">No career goals have been added for this branch yet.</p>
              ) : (
                <ChipPicker
                  options={goals.data.map((g) => ({ id: g.goal_id, label: g.name }))}
                  value={v.career_goal_ids}
                  max={3}
                  onChange={(career_goal_ids) => setV((p) => ({ ...p, career_goal_ids }))}
                />
              )}
            </div>
          </div>
          <div className="sm:col-span-2">
            <p className="text-[12.5px] font-semibold text-ink">Interests</p>
            <div className="mt-2">
              <ChipPicker
                options={INTEREST_OPTIONS}
                value={v.interests}
                allowCustom
                onChange={(interests) => setV((p) => ({ ...p, interests }))}
              />
            </div>
          </div>
          <div className="sm:col-span-2">
            <p className="text-[12.5px] font-semibold text-ink">Skills you already have</p>
            <div className="mt-2">
              {skills.loading ? (
                <Spinner />
              ) : !skills.data?.length ? (
                <p className="text-[13px] text-ink/60">No skills have been added yet.</p>
              ) : (
                <ChipPicker
                  options={skills.data.map((s) => ({ id: s.skill_id, label: s.name }))}
                  value={v.skill_ids}
                  onChange={(skill_ids) => setV((p) => ({ ...p, skill_ids }))}
                />
              )}
            </div>
          </div>
          <div className="sm:col-span-2 flex flex-wrap items-center justify-between gap-3">
            <p className="text-[12px] text-ink/55">
              Pseudonym id (used for the AI copilot instead of your name):{' '}
              <b className="text-navy">{profile.data.pseudonym_id || 'not generated yet'}</b>
            </p>
            <Button type="submit" disabled={busy}>
              {busy ? 'Saving…' : 'Save profile'}
            </Button>
          </div>
        </form>
      </Card>

      <Card
        title="Skill levels"
        action={
          <Button to="/app/assessment" variant="outline" size="sm">
            Take or retake assessment
          </Button>
        }
      >
        {levels.loading ? (
          <Spinner />
        ) : levels.data?.length ? (
          <ul className="grid gap-2 sm:grid-cols-2">
            {levels.data.map((s) => (
              <li
                key={s.skill_id}
                className="flex items-center justify-between rounded-lg bg-mist px-3 py-2 text-[13px]"
              >
                <span>{s.name}</span>
                <LevelBadge level={s.level} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-[13px] text-ink/60">
            No skill levels yet. Take the baseline assessment to get them.
          </p>
        )}
      </Card>

      <Card title="Gemini assistance">
        <p className="text-[13px] text-ink/70">
          Status: {profile.data.gemini_allowed ? <Badge tone="green">On</Badge> : <Badge>Off</Badge>}. Only
          pseudonymous data is shared, never your name, email or USN.
        </p>
        <div className="mt-3">
          <Button variant="outline" size="sm" onClick={() => changeGemini(!profile.data.gemini_allowed)}>
            {profile.data.gemini_allowed ? 'Opt out of Gemini' : 'Allow Gemini'}
          </Button>
        </div>
      </Card>
      <NextStep to="/app/subjects" label="Open subjects">
        Add exam dates and how hard each subject feels, so the plan knows what is urgent.
      </NextStep>
    </div>
  )
}
