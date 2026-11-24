import { useState } from 'react'
import { getBranches, getCareerGoals } from '../../api/academics/careerGoals'
import { getProfile, updateProfile } from '../../api/student/profile'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import NextStep from '../../components/student/NextStep'

export default function CareerGoalPage() {
  const profile = useAsync(getProfile, [])
  const branches = useAsync(getBranches, [])
  const [branch, setBranch] = useState(null)
  const [msg, setMsg] = useState(null)
  const active = branch ?? profile.data?.branch ?? ''
  const goals = useAsync(() => (active ? getCareerGoals(active) : []), [active])

  async function pick(goalId) {
    setMsg(null)
    try {
      const p = profile.data || {}
      const sameBranch = active === p.branch
      // The chosen goal becomes the main one; keep the other saved goals (max 3) and everything else on the profile.
      const others = sameBranch ? (p.career_goal_ids || []).filter((g) => g !== goalId) : []
      await updateProfile({
        branch: active,
        semester: p.semester ?? null,
        weekly_hours: p.weekly_hours ?? null,
        interests: p.interests || [],
        skill_ids: p.skill_ids || [],
        career_goal_ids: [goalId, ...others].slice(0, 3),
      })
      setMsg({ tone: 'success', text: 'Career goal saved. Your gap analysis and plan will use it.' })
      profile.reload()
    } catch (e) {
      setMsg({ tone: 'error', text: e.message })
    }
  }

  if (profile.loading || branches.loading) return <Spinner />
  if (profile.error || branches.error)
    return <Alert tone="error">{(profile.error || branches.error).message}</Alert>

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Branch and career goal</h1>
      {msg && <Alert tone={msg.tone}>{msg.text}</Alert>}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Branch">
        {branches.data?.map((b) => (
          <button
            key={b.code}
            role="tab"
            aria-selected={active === b.code}
            disabled={b.supported === false}
            onClick={() => setBranch(b.code)}
            className={`rounded-full px-5 py-2 text-[13px] font-semibold transition disabled:cursor-not-allowed disabled:opacity-50 ${active === b.code ? 'bg-brand text-white shadow-soft' : 'border border-brand-100 bg-white text-navy hover:bg-brand-50'}`}
          >
            {b.code}
          </button>
        ))}
      </div>
      {goals.loading ? (
        <Spinner />
      ) : !active ? (
        <EmptyState icon="target" title="Pick a branch">
          Career goals are listed per branch.
        </EmptyState>
      ) : !goals.data?.length ? (
        <EmptyState icon="target" title="No career goals for this branch yet">
          Goals come from curated data. They appear after an admin imports them.
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {goals.data.map((g) => (
            <Card
              key={g.goal_id}
              title={g.name}
              action={
                profile.data?.career_goal_id === g.goal_id ? (
                  <span className="text-[12px] font-semibold text-brand-600">Selected</span>
                ) : (
                  <Button size="sm" onClick={() => pick(g.goal_id)}>
                    Choose
                  </Button>
                )
              }
            >
              <p className="text-[12.5px] text-ink/65">
                {g.description || `Target skills for ${g.name} come from reviewed job and role data.`}
              </p>
            </Card>
          ))}
        </div>
      )}
      <NextStep to="/app/subjects" label="Open subjects">
        Add exam dates and how hard each subject feels, so the plan knows what is urgent.
      </NextStep>
    </div>
  )
}
