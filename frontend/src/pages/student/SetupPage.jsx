import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { getBranches, getCareerGoals } from '../../api/academics/careerGoals'
import { updateProfile } from '../../api/student/profile'
import { useSetupGate } from '../../components/student/SetupGate'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Logo from '../../components/ui/Logo'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import useAuth from '../../hooks/useAuth'

const STEPS = ['About you', 'Your goal', 'Your time']

// First screen after login: three short steps, then the home page. Everything here can be changed
// later from Profile in the menu.
export default function SetupPage() {
  const { user } = useAuth()
  const gate = useSetupGate()
  const navigate = useNavigate()
  const branches = useAsync(getBranches, [])
  const [step, setStep] = useState(0)
  const [v, setV] = useState({ branch: '', semester: '', career_goal_id: '', weekly_hours: '' })
  const [err, setErr] = useState(null)
  const [busy, setBusy] = useState(false)
  const goals = useAsync(() => (v.branch ? getCareerGoals(v.branch) : []), [v.branch])

  const canNext = [
    Boolean(v.branch && v.semester),
    Boolean(v.career_goal_id),
    Number(v.weekly_hours) > 0,
  ][step]

  async function finish() {
    setBusy(true)
    setErr(null)
    try {
      await updateProfile({
        branch: v.branch,
        semester: Number(v.semester),
        career_goal_id: v.career_goal_id,
        weekly_hours: Number(v.weekly_hours),
      })
      gate.reload()
      navigate('/app', { replace: true })
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (branches.loading) return <Spinner full label="Loading…" />
  const branchName = branches.data?.find((b) => b.code === v.branch)?.name
  const goalName = goals.data?.find((g) => g.goal_id === v.career_goal_id)?.name

  return (
    <div className="min-h-screen bg-mist px-4 py-8">
      <div className="mx-auto max-w-xl">
        <Logo className="mb-6" />
        <h1 className="text-2xl font-bold text-navy">
          Welcome{user?.name ? `, ${user.name.split(' ')[0]}` : ''}. Let&apos;s set you up.
        </h1>
        <p className="mt-1 text-[13.5px] text-ink/70">
          Three quick questions so your plan fits you. You can change any of this later from Profile in the menu.
        </p>

        <ol className="mt-5 flex gap-2" aria-label="Progress">
          {STEPS.map((s, i) => (
            <li key={s} className="flex-1">
              <div className={`h-1.5 rounded-full ${i <= step ? 'bg-lk-btn' : 'bg-brand-100'}`} />
              <p className={`mt-1 text-[11.5px] font-semibold ${i === step ? 'text-navy' : 'text-ink/45'}`}>
                {i + 1}. {s}
              </p>
            </li>
          ))}
        </ol>

        <Card className="mt-4">
          {err && <Alert tone="error" className="mb-4">{err}</Alert>}

          {step === 0 && (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field
                as="select"
                id="branch"
                label="Branch"
                value={v.branch}
                onChange={(e) => setV((p) => ({ ...p, branch: e.target.value, career_goal_id: '' }))}
              >
                <option value="">Select branch</option>
                {branches.data?.map((b) => (
                  <option key={b.code} value={b.code} disabled={b.supported === false}>
                    {b.name}
                    {b.supported === false ? ' (data not ready)' : ''}
                  </option>
                ))}
              </Field>
              <Field
                as="select"
                id="semester"
                label="Current semester"
                value={v.semester}
                onChange={(e) => setV((p) => ({ ...p, semester: e.target.value }))}
              >
                <option value="">Select semester</option>
                {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
                  <option key={s} value={s}>
                    {s}
                  </option>
                ))}
              </Field>
            </div>
          )}

          {step === 1 && (
            <div>
              <p className="mb-3 text-[13px] text-ink/70">What do you want to be doing after college?</p>
              {goals.loading ? (
                <Spinner />
              ) : !goals.data?.length ? (
                <Alert tone="warning">No career goals have been added for this branch yet.</Alert>
              ) : (
                <ul className="grid max-h-80 gap-2 overflow-y-auto pr-1 sm:grid-cols-2">
                  {goals.data.map((g) => (
                    <li key={g.goal_id}>
                      <button
                        type="button"
                        aria-pressed={v.career_goal_id === g.goal_id}
                        onClick={() => setV((p) => ({ ...p, career_goal_id: g.goal_id }))}
                        className={`w-full rounded-xl border px-3 py-2.5 text-left text-[13px] font-medium transition ${
                          v.career_goal_id === g.goal_id
                            ? 'border-lk-btn bg-brand-100 text-lk-btn'
                            : 'border-brand-100 bg-white text-navy hover:bg-brand-50'
                        }`}
                      >
                        {g.name}
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}

          {step === 2 && (
            <div className="space-y-4">
              <Field
                id="hours"
                type="number"
                min="1"
                max="168"
                step="0.5"
                label="How many hours a week can you study, outside class?"
                hint="Be realistic. The plan fits tasks inside this number."
                value={v.weekly_hours}
                onChange={(e) => setV((p) => ({ ...p, weekly_hours: e.target.value }))}
              />
              <dl className="rounded-xl bg-brand-50/60 p-3 text-[13px] text-ink/80">
                <div className="flex justify-between gap-3"><dt>Branch</dt><dd className="font-semibold">{branchName}</dd></div>
                <div className="flex justify-between gap-3"><dt>Semester</dt><dd className="font-semibold">{v.semester}</dd></div>
                <div className="flex justify-between gap-3"><dt>Goal</dt><dd className="font-semibold">{goalName}</dd></div>
              </dl>
            </div>
          )}

          <div className="mt-6 flex items-center justify-between">
            <Button variant="ghost" onClick={() => setStep((s) => s - 1)} disabled={step === 0 || busy}>
              ← Back
            </Button>
            {step < STEPS.length - 1 ? (
              <Button onClick={() => setStep((s) => s + 1)} disabled={!canNext}>
                Continue →
              </Button>
            ) : (
              <Button onClick={finish} disabled={!canNext || busy}>
                {busy ? 'Saving…' : 'Finish and go to Home'}
              </Button>
            )}
          </div>
        </Card>
      </div>
    </div>
  )
}
