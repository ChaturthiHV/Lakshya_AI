import { useState } from 'react'
import { getFeasibility, getSkillGap } from '../../api/academics/skillGap'
import FeasibilityNotice from '../../components/academics/FeasibilityNotice'
import GapTable from '../../components/academics/GapTable'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import EmptyState from '../../components/ui/EmptyState'
import Field from '../../components/ui/Field'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import NextStep from '../../components/student/NextStep'

export default function SkillGapPage() {
  const gap = useAsync(getSkillGap, [])
  const [date, setDate] = useState('')
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  async function check(e) {
    e.preventDefault()
    setBusy(true)
    setErr(null)
    try {
      setResult(await getFeasibility(date))
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  if (gap.loading) return <Spinner />
  if (gap.error) return <Alert tone="error">{gap.error.message}</Alert>
  const items = gap.data?.items

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Skill-gap analysis</h1>
      {!items?.length ? (
        <EmptyState
          icon="target"
          title="No gap analysis yet"
          action={
            <Button to="/app/assessment" size="sm">
              Take the assessment
            </Button>
          }
        >
          Choose a career goal and complete the baseline assessment to see your gaps.
        </EmptyState>
      ) : (
        <>
          <p className="text-[13px] text-ink/65">
            Goal: <b className="text-navy">{gap.data.goal_name}</b>. Skills are listed in prerequisite order.
          </p>
          <GapTable items={items} />
          <div className="flex justify-end">
            <Button to="/app/courses" variant="outline" size="sm">
              Find courses for these gaps
            </Button>
          </div>
          <Card title="Is my target date realistic?">
            <form onSubmit={check} className="flex flex-wrap items-end gap-3">
              <Field
                id="target"
                type="date"
                label="Target date"
                required
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
              <Button type="submit" disabled={busy || !date}>
                {busy ? 'Checking…' : 'Check feasibility'}
              </Button>
            </form>
            {err && (
              <Alert tone="error" className="mt-3">
                {err}
              </Alert>
            )}
            <div className="mt-3">
              <FeasibilityNotice result={result} />
            </div>
          </Card>
        </>
      )}
      <NextStep to="/app/roadmap" label="Open your weekly plan">
        Your gap and your exams are turned into tasks for each day.
      </NextStep>
    </div>
  )
}
