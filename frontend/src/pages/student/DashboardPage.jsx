import { useState } from 'react'
import { getDashboard } from '../../api/student/dashboard'
import { listReminders, markAllRead, markReminderRead } from '../../api/student/reminders'
import { checkIn } from '../../api/planning/checkin'
import AttendanceBar from '../../components/academics/AttendanceBar'
import DayPlan from '../../components/planning/DayPlan'
import RiskBadge from '../../components/planning/RiskBadge'
import ReminderList from '../../components/student/ReminderList'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import useAuth from '../../hooks/useAuth'

// The dashboard has no logic of its own: it shows what the other modules return.
export default function DashboardPage() {
  const { user } = useAuth()
  const dash = useAsync(getDashboard, [])
  const rem = useAsync(listReminders, [])
  const [busyId, setBusyId] = useState(null)
  const [err, setErr] = useState(null)

  async function onCheckin(task, status) {
    setBusyId(task.task_id)
    setErr(null)
    try {
      await checkIn(task.task_id, status)
      dash.reload()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusyId(null)
    }
  }

  if (dash.loading) return <Spinner label="Loading your dashboard…" />
  if (dash.error) return <Alert tone="error">{dash.error.message}</Alert>
  const d = dash.data || {}

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-navy">
          Hello{user?.name ? `, ${user.name.split(' ')[0]}` : ''}
        </h1>
        <div className="flex items-center gap-3">
          <span className="text-[12px] text-ink/60">Plan status</span>
          <RiskBadge status={d.risk?.status} />
        </div>
      </div>
      {d.risk?.reasons?.length > 0 && <Alert tone="warning">{d.risk.reasons.join(' ')}</Alert>}
      {err && <Alert tone="error">{err}</Alert>}

      <div className="grid gap-5 lg:grid-cols-[1.4fr_1fr]">
        <Card
          title="Today's plan"
          action={
            <Button to="/app/roadmap" variant="ghost" size="sm">
              Full roadmap
            </Button>
          }
        >
          {d.today?.tasks?.length ? (
            <DayPlan day={d.today} onCheckin={onCheckin} busyId={busyId} />
          ) : (
            <EmptyState
              icon="calendar"
              title="No plan yet"
              action={
                <Button to="/app/roadmap" size="sm">
                  Open roadmap
                </Button>
              }
            >
              Set your profile and career goal, then generate a plan.
            </EmptyState>
          )}
        </Card>

        <div className="space-y-5">
          <Card
            title="Attendance alerts"
            action={
              <Button to="/app/attendance" variant="ghost" size="sm">
                Details
              </Button>
            }
          >
            {d.attendance_alerts?.length ? (
              <div className="space-y-3">
                {d.attendance_alerts.map((a) => (
                  <AttendanceBar key={a.subject_code || a.subject_name} item={a} />
                ))}
              </div>
            ) : (
              <p className="text-[13px] text-ink/60">No attendance alerts.</p>
            )}
          </Card>
          <Card
            title="Progress"
            action={
              <Button to="/app/progress" variant="ghost" size="sm">
                See more
              </Button>
            }
          >
            {d.progress?.completion_rate != null ? (
              <p className="text-[13px] text-ink/80">
                Completion rate: <b className="text-navy">{Math.round(d.progress.completion_rate * 100)}%</b>
              </p>
            ) : (
              <p className="text-[13px] text-ink/60">Progress appears after your first check-ins.</p>
            )}
          </Card>
        </div>
      </div>

      <Card title="Reminders">
        {rem.loading ? (
          <Spinner />
        ) : rem.error ? (
          <Alert tone="error">{rem.error.message}</Alert>
        ) : (
          <ReminderList
            items={rem.data}
            onRead={async (id) => {
              await markReminderRead(id)
              rem.reload()
            }}
            onReadAll={async () => {
              await markAllRead()
              rem.reload()
            }}
          />
        )}
      </Card>
    </div>
  )
}
