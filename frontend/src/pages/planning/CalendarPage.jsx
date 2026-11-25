import { useRef, useState } from 'react'
import { format, parseISO, startOfMonth } from 'date-fns'
import { getTimeline, getMonth, markSlotBusy, clearSlot, moveTaskSlot } from '../../api/planning/calendar'
import { checkIn } from '../../api/planning/checkin'
import Timeline24Hour from '../../components/planning/Timeline24Hour'
import MonthCalendar from '../../components/planning/MonthCalendar'
import WeeklyTimetable from '../../components/planning/WeeklyTimetable'
import TimetableUploadModal from '../../components/planning/TimetableUploadModal'
import { eventMeta } from '../../components/planning/eventStyles'
import Card from '../../components/ui/Card'
import Button from '../../components/ui/Button'
import Alert from '../../components/ui/Alert'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

const iso = (d) => format(d, 'yyyy-MM-dd')

function Stat({ label, value, tone }) {
  return (
    <div className={`rounded-xl border px-3 py-2 ${tone}`}>
      <p className="text-[18px] font-bold leading-none">{value ?? 0}<span className="ml-0.5 text-[11px] font-semibold opacity-70">h</span></p>
      <p className="mt-1 text-[10.5px] font-semibold uppercase tracking-wide opacity-70">{label}</p>
    </div>
  )
}

function rangeText(e) {
  const s = parseISO(e.start_date)
  return e.end_date ? `${format(s, 'd MMM')} – ${format(parseISO(e.end_date), 'd MMM')}` : format(s, 'd MMM')
}

export default function CalendarPage() {
  const [selectedDate, setSelectedDate] = useState(() => iso(new Date()))
  const [month, setMonth] = useState(() => startOfMonth(new Date()))
  const [uploadOpen, setUploadOpen] = useState(false)
  const [busyAction, setBusyAction] = useState(false)
  const [actionErr, setActionErr] = useState(null)
  const dayRef = useRef(null)

  const schedule = useAsync(() => getTimeline(selectedDate), [selectedDate])
  const monthData = useAsync(() => getMonth(month.getFullYear(), month.getMonth() + 1), [iso(month)])

  function selectDate(d, jumpMonth = false) {
    setSelectedDate(d)
    if (jumpMonth) setMonth(startOfMonth(parseISO(d)))
    // On narrow screens the day view sits below the month grid, so bring it into view.
    if (!jumpMonth && window.matchMedia('(max-width: 1279px)').matches) {
      requestAnimationFrame(() => dayRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
    }
  }

  async function run(fn, fallback) {
    setBusyAction(true)
    setActionErr(null)
    try {
      await fn()
      schedule.reload()
      monthData.reload()
    } catch (err) {
      setActionErr(err.message || fallback)
    } finally {
      setBusyAction(false)
    }
  }

  const handleMarkBusy = (d, hour, reason) => run(() => markSlotBusy(d, hour, reason), 'Failed to mark hour as busy.')
  const handleClearSlot = (slotId) => run(() => clearSlot(slotId), 'Failed to clear slot.')
  const handleMoveTask = (taskId, d, hour) => run(() => moveTaskSlot(taskId, d, hour), 'Failed to move task timing.')
  const handleCheckin = (task, status) => run(() => checkIn(task.task_id, status), 'Failed to check in task.')

  function handleExtracted(res) {
    schedule.reload()
    monthData.reload()
    // Show the month of the first uploaded academic date so the new events are visible straight away.
    const first = (res.calendar_events || []).map((e) => e.date).sort()[0]
    if (first) setMonth(startOfMonth(parseISO(first)))
  }

  const s = schedule.data
  const stats = s?.stats || {}
  const dayEvents = s?.academic_events || []
  const md = monthData.data
  const days = md?.days || {}

  // Unique academic events of the visible month (a multi-day exam window is listed once).
  const monthEvents = Object.values(days)
    .flatMap((d) => d.events)
    .filter((e, i, arr) => arr.findIndex((x) => x.event_id === e.event_id) === i)
    .sort((a, b) => a.start_date.localeCompare(b.start_date))

  const selectedLabel = format(parseISO(selectedDate), 'EEEE, d MMMM yyyy')

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-navy">Calendar &amp; Timetable</h1>
          <p className="mt-1 max-w-xl text-[13px] text-ink/70">
            Your academic calendar by month, and every date&apos;s 0–24 hour plan: college classes, exams, busy hours and AI-scheduled study.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => setUploadOpen(true)}>📷 Upload timetable / calendar</Button>
        </div>
      </div>

      {actionErr && <Alert tone="error">{actionErr}</Alert>}
      {monthData.error && <Alert tone="error">{monthData.error.message}</Alert>}

      <div className="grid items-start gap-6 xl:grid-cols-2">
        {/* ── Month calendar + academic dates ───────────────────────── */}
        <div className="space-y-6">
          <Card>
            <MonthCalendar
              month={month}
              selected={selectedDate}
              days={days}
              loading={monthData.loading}
              onSelect={selectDate}
              onMonthChange={setMonth}
            />
          </Card>

          <Card title={`Academic dates · ${format(month, 'MMMM')}`}>
            {monthEvents.length === 0 ? (
              <p className="text-[13px] text-ink/60">
                No academic dates this month.{' '}
                <button type="button" onClick={() => setUploadOpen(true)} className="font-semibold text-lk-btn underline">
                  Upload your academic calendar
                </button>{' '}
                to see internals, exams and holidays here.
              </p>
            ) : (
              <ul className="space-y-1.5">
                {monthEvents.map((e) => (
                  <li key={e.event_id}>
                    <button
                      type="button"
                      onClick={() => selectDate(e.start_date)}
                      className="flex w-full items-center justify-between gap-3 rounded-xl border border-brand-100 bg-white px-3 py-2 text-left text-[12.5px] transition hover:bg-brand-50"
                    >
                      <span className="flex min-w-0 items-center gap-2">
                        <span className={`shrink-0 rounded-full border px-2 py-px text-[10.5px] font-semibold ${eventMeta(e.type).chip}`}>
                          {eventMeta(e.type).label}
                        </span>
                        <span className="truncate font-medium text-navy">{e.title}</span>
                      </span>
                      <span className="shrink-0 text-ink/60">{rangeText(e)}</span>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        {/* ── Selected day, 0–24 h ─────────────────────────────────── */}
        <div ref={dayRef} className="scroll-mt-4">
          <Card>
            <div className="mb-4 flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="text-[11px] font-semibold uppercase tracking-wide text-lk-blue">Day plan · 00:00 to 24:00</p>
                <h2 className="font-serif text-xl font-bold text-navy">{selectedLabel}</h2>
              </div>
              <div className="grid grid-cols-4 gap-2 text-navy">
                <Stat label="College" value={stats.college_hours} tone="border-brand-100 bg-brand-50" />
                <Stat label="Study" value={stats.learning_hours} tone="border-emerald-200 bg-emerald-50 text-emerald-900" />
                <Stat label="Free" value={stats.free_hours} tone="border-slate-200 bg-slate-50 text-slate-800" />
                <Stat label="Busy" value={stats.busy_hours} tone="border-amber-200 bg-amber-50 text-amber-900" />
              </div>
            </div>

            {dayEvents.length > 0 && (
              <div className="mb-4 space-y-1.5">
                {dayEvents.map((e) => (
                  <div key={e.event_id} className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-[12.5px] ${eventMeta(e.type).chip}`}>
                    <span className="font-bold">{eventMeta(e.type).label}</span>
                    <span className="font-medium">{e.title}</span>
                    {e.end_date && <span className="ml-auto opacity-70">until {format(parseISO(e.end_date), 'd MMM')}</span>}
                  </div>
                ))}
              </div>
            )}

            {schedule.loading && !s ? (
              <Spinner label="Loading day timeline…" />
            ) : schedule.error ? (
              <Alert tone="error">{schedule.error.message}</Alert>
            ) : (
              <Timeline24Hour
                timeline={s?.timeline_24h || []}
                date={selectedDate}
                onMarkBusy={handleMarkBusy}
                onClearSlot={handleClearSlot}
                onMoveTask={handleMoveTask}
                onCheckinTask={handleCheckin}
                busy={busyAction}
              />
            )}
          </Card>
        </div>
      </div>

      <Card title="Weekly timetable">
        {md && !md.has_timetable ? (
          <p className="text-[13px] text-ink/60">
            No timetable saved yet.{' '}
            <button type="button" onClick={() => setUploadOpen(true)} className="font-semibold text-lk-btn underline">
              Upload a timetable photo
            </button>{' '}
            and your classes will repeat every week in the calendar.
          </p>
        ) : (
          <WeeklyTimetable slots={md?.weekly_timetable || []} />
        )}
      </Card>

      <TimetableUploadModal open={uploadOpen} onClose={() => setUploadOpen(false)} onExtracted={handleExtracted} />
    </div>
  )
}
