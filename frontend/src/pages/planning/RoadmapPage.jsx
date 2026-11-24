import { useState } from 'react'
import { Link } from 'react-router-dom'
import { checkIn } from '../../api/planning/checkin'
import { getRecovery } from '../../api/learning/copilot'
import { getWeek, regeneratePlan, setMinimumPlan } from '../../api/planning/roadmap'
import RecoveryNote from '../../components/learning/RecoveryNote'
import WeekPlan from '../../components/planning/WeekPlan'
import WhyTaskDrawer from '../../components/planning/WhyTaskDrawer'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import NextStep from '../../components/student/NextStep'

export default function RoadmapPage() {
  const week = useAsync(() => getWeek(), [])
  const hasMissed = week.data?.days?.some((d) => d.tasks.some((t) => t.status === 'missed'))
  const recovery = useAsync(() => (hasMissed ? getRecovery() : null), [hasMissed])
  const [busyId, setBusyId] = useState(null)
  const [working, setWorking] = useState(false)
  const [why, setWhy] = useState(null)
  const [err, setErr] = useState(null)

  async function guard(fn) {
    setErr(null)
    try {
      await fn()
      week.reload()
    } catch (e) {
      setErr(e.message)
    }
  }

  const onCheckin = async (task, status) => {
    setBusyId(task.task_id)
    await guard(() => checkIn(task.task_id, status))
    setBusyId(null)
  }
  const run = async (fn) => {
    setWorking(true)
    await guard(fn)
    setWorking(false)
  }

  if (week.loading) return <Spinner label="Loading your roadmap…" />
  if (week.error) return <Alert tone="error">{week.error.message}</Alert>
  const w = week.data

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-navy">Weekly roadmap</h1>
        <div className="flex flex-wrap gap-2">
          <Link to="/app/calendar">
            <Button variant="outline" size="sm">
              📅 24-Hour Calendar
            </Button>
          </Link>
          <Button
            variant={w?.min_plan ? 'primary' : 'outline'}
            size="sm"
            disabled={working}
            onClick={() => run(() => setMinimumPlan(!w?.min_plan))}
          >
            {w?.min_plan ? 'Minimum plan: on' : 'Busy week? Minimum plan'}
          </Button>
          <Button variant="outline" size="sm" disabled={working} onClick={() => run(regeneratePlan)}>
            Regenerate plan
          </Button>
        </div>
      </div>
      {err && <Alert tone="error">{err}</Alert>}
      {w?.min_plan && (
        <Alert tone="info">Minimum plan is on: only the highest-priority tasks are kept this week.</Alert>
      )}
      <RecoveryNote note={recovery.data} />
      {!w?.days?.length ? (
        <EmptyState
          icon="route"
          title="No plan yet"
          action={
            <Button size="sm" disabled={working} onClick={() => run(regeneratePlan)}>
              Generate my plan
            </Button>
          }
        >
          A plan needs your branch, semester, career goal and weekly study hours.
        </EmptyState>
      ) : (
        <WeekPlan week={w} onCheckin={onCheckin} onWhy={setWhy} busyId={busyId} />
      )}
      {why && <WhyTaskDrawer task={why} onClose={() => setWhy(null)} />}
      <NextStep to="/app/resources" label="Find study material">
        Each task links to VTU-specific videos and notes. Browse them all here.
      </NextStep>
    </div>
  )
}
