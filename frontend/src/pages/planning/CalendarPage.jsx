import { useState } from 'react'
import { format, addDays, subDays } from 'date-fns'
import { getTimeline, markSlotBusy, clearSlot, moveTaskSlot } from '../../api/planning/calendar'
import { checkIn } from '../../api/planning/checkin'
import Timeline24Hour from '../../components/planning/Timeline24Hour'
import TimetableUploadModal from '../../components/planning/TimetableUploadModal'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Alert from '../../components/ui/Alert'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function CalendarPage() {
  const [selectedDate, setSelectedDate] = useState(() => format(new Date(), 'yyyy-MM-dd'))
  const [uploadOpen, setUploadOpen] = useState(false)
  const [busyAction, setBusyAction] = useState(false)
  const [actionErr, setActionErr] = useState(null)

  const schedule = useAsync(() => getTimeline(selectedDate), [selectedDate])

  function handleDateChange(offset) {
    const cur = new Date(selectedDate)
    const next = offset > 0 ? addDays(cur, offset) : subDays(cur, Math.abs(offset))
    setSelectedDate(format(next, 'yyyy-MM-dd'))
  }

  async function handleMarkBusy(d, hour, reason) {
    setBusyAction(true)
    setActionErr(null)
    try {
      await markSlotBusy(d, hour, reason)
      schedule.reload()
    } catch (err) {
      setActionErr(err.message || 'Failed to mark hour as busy.')
    } finally {
      setBusyAction(false)
    }
  }

  async function handleClearSlot(slotId) {
    setBusyAction(true)
    setActionErr(null)
    try {
      await clearSlot(slotId)
      schedule.reload()
    } catch (err) {
      setActionErr(err.message || 'Failed to clear slot.')
    } finally {
      setBusyAction(false)
    }
  }

  async function handleMoveTask(taskId, d, hour) {
    setBusyAction(true)
    setActionErr(null)
    try {
      await moveTaskSlot(taskId, d, hour)
      schedule.reload()
    } catch (err) {
      setActionErr(err.message || 'Failed to move task timing.')
    } finally {
      setBusyAction(false)
    }
  }

  async function handleCheckinTask(task, status) {
    setBusyAction(true)
    setActionErr(null)
    try {
      await checkIn(task.task_id, status)
      schedule.reload()
    } catch (err) {
      setActionErr(err.message || 'Failed to check in task.')
    } finally {
      setBusyAction(false)
    }
  }

  const s = schedule.data
  const stats = s?.stats || {}
  const events = s?.academic_events || []

  return (
    <div className="space-y-6">
      {/* Top Banner: Title and Actions */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy">24-Hour Calendar & Timetable</h1>
          <p className="mt-1 text-[13px] text-ink/70">
            Hourly timeline (0 to 24 hrs) integrating college classes, exam windows, and AI-scheduled learning.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button variant="outline" onClick={() => setUploadOpen(true)}>
            📷 Upload Timetable / Calendar Photo
          </Button>
          <Button variant="ghost" onClick={() => schedule.reload()} disabled={schedule.loading}>
            ↻ Refresh Schedule
          </Button>
        </div>
      </div>

      {actionErr && <Alert tone="error">{actionErr}</Alert>}

      {/* Date Navigation & Summary Stats Bar */}
      <Card className="!p-4">
        <div className="flex flex-wrap items-center justify-between gap-4">
          {/* Date Picker Controls */}
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => handleDateChange(-1)}
              className="rounded-xl border border-brand-200 bg-white px-3 py-1.5 text-[13px] font-bold text-navy hover:bg-brand-50 transition"
              title="Previous Day"
            >
              ← Prev
            </button>
            <button
              type="button"
              onClick={() => setSelectedDate(format(new Date(), 'yyyy-MM-dd'))}
              className={`rounded-xl border px-3 py-1.5 text-[13px] font-semibold transition ${
                selectedDate === format(new Date(), 'yyyy-MM-dd')
                  ? 'border-lk-btn bg-brand-100 text-lk-btn'
                  : 'border-brand-200 bg-white text-navy hover:bg-brand-50'
              }`}
            >
              Today
            </button>
            <button
              type="button"
              onClick={() => handleDateChange(1)}
              className="rounded-xl border border-brand-200 bg-white px-3 py-1.5 text-[13px] font-bold text-navy hover:bg-brand-50 transition"
              title="Next Day"
            >
              Next →
            </button>
            <input
              type="date"
              value={selectedDate}
              onChange={(e) => setSelectedDate(e.target.value)}
              className="rounded-xl border border-brand-200 bg-white px-3 py-1.5 text-[13px] text-navy shadow-2xs focus:border-lk-btn focus:outline-none"
            />
          </div>

          {/* Daily Hours Breakdown Chips */}
          <div className="flex flex-wrap items-center gap-2 text-[12px]">
            <span className="rounded-lg bg-blue-50 px-2.5 py-1 font-semibold text-blue-900 border border-blue-200">
              🏫 College: {stats.college_hours || 0}h
            </span>
            <span className="rounded-lg bg-emerald-50 px-2.5 py-1 font-semibold text-emerald-900 border border-emerald-200">
              🎯 AI Learning: {stats.learning_hours || 0}h
            </span>
            <span className="rounded-lg bg-slate-100 px-2.5 py-1 font-semibold text-slate-800 border border-slate-200">
              ⚡ Free: {stats.free_hours || 0}h
            </span>
            <span className="rounded-lg bg-amber-50 px-2.5 py-1 font-semibold text-amber-900 border border-amber-200">
              🚫 Busy: {stats.busy_hours || 0}h
            </span>
            <span className="rounded-lg bg-purple-50 px-2.5 py-1 font-semibold text-purple-900 border border-purple-200">
              💤 Sleep: {stats.sleep_hours || 0}h
            </span>
          </div>
        </div>

        {/* Academic Calendar Events Banner for this date */}
        {events.length > 0 && (
          <div className="mt-3 rounded-xl border border-rose-200 bg-rose-50/70 p-3 text-[12.5px] text-rose-900 flex items-center gap-2">
            <span className="font-bold">📅 Academic Notice:</span>
            <span>{events.map((e) => e.title).join(' · ')}</span>
          </div>
        )}
      </Card>

      {/* 24-Hour Grid Section */}
      <Card>
        {schedule.loading ? (
          <Spinner label="Loading 24-hour day timeline…" />
        ) : schedule.error ? (
          <Alert tone="error">{schedule.error.message}</Alert>
        ) : (
          <Timeline24Hour
            timeline={s?.timeline_24h || []}
            date={selectedDate}
            onMarkBusy={handleMarkBusy}
            onClearSlot={handleClearSlot}
            onMoveTask={handleMoveTask}
            onCheckinTask={handleCheckinTask}
            busy={busyAction}
          />
        )}
      </Card>

      {/* Timetable Upload Modal */}
      <TimetableUploadModal
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onExtracted={() => schedule.reload()}
      />
    </div>
  )
}
