import { useEffect, useState, useMemo } from 'react'
import { Calendar, dateFnsLocalizer } from 'react-big-calendar'
import 'react-big-calendar/lib/css/react-big-calendar.css'
import { format, parse, startOfWeek, getDay } from 'date-fns'
import { enIN } from 'date-fns/locale'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, Empty, Modal } from '../ui'

const localizer = dateFnsLocalizer({
  format,
  parse,
  startOfWeek: (d) => startOfWeek(d, { weekStartsOn: 1 }),
  getDay,
  locales: { 'en-IN': enIN },
})

const TYPE_COLORS = {
  holiday: '#00a86b',
  fest: '#00a86b',
  'theory exam': '#f0436a',
  'internal test': '#f0436a',
  'practical exam': '#f0436a',
  'lab exam': '#f0436a',
  submission: '#ffd23f',
  'project review': '#ffd23f',
  'semester start or end': '#2f4bff',
  drive: '#8097ff',
  study: '#c9d3f5',
}

const LEGEND = [
  ['Holiday', '#00a86b'],
  ['CIE / exam', '#f0436a'],
  ['Submission', '#ffd23f'],
  ['Class period', '#2f4bff'],
  ['Campus drive', '#8097ff'],
]

const TYPE_LABEL = {
  holiday: 'Holiday',
  fest: 'Fest',
  'internal test': 'CIE',
  'theory exam': 'Exam',
  'practical exam': 'Practical',
  'lab exam': 'Lab exam',
  submission: 'Submission',
  'project review': 'Review',
  'semester start or end': 'Class period',
}

const IMPORTANT = Object.keys(TYPE_LABEL)

const COMMENCE_RE = /commencement|commence\b|classes?\s+(begin|start)|reopening/i
const LWD_RE = /last\s+working\s+day|last\s+day\s+of\s+(instruction|classes)|end\s+of\s+classes/i

const toDate = (iso) => new Date(`${iso}T00:00:00`)
const pretty = (iso) => toDate(iso).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })
const prettyShort = (iso) => toDate(iso).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
const daysFromToday = (iso) => Math.round((toDate(iso) - new Date(new Date().toDateString())) / 86400000)
const daysText = (n) => (n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : `in ${n} days`)

export function CalendarPage() {
  const { user, toast } = useApp()
  const [calData, setCalData] = useState(null)
  const [filterType, setFilterType] = useState('all')
  const [form, setForm] = useState({ title: '', event_type: 'other', start_date: '', end_date: '', subject_code: '' })
  const [review, setReview] = useState(null) // { rows, window, window_note, dropped_before_commencement }
  const [picked, setPicked] = useState({})
  const [uploading, setUploading] = useState(false)

  const load = async () => {
    if (!user) return
    setCalData(await api('/api/student/planning/calendar'))
  }

  useEffect(() => {
    load()
  }, [user])

  const events = useMemo(() => {
    if (!calData) return []
    const combined = [
      ...calData.events.map((e) => ({
        id: e.id,
        scope: e.scope,
        title: e.title,
        type: e.event_type,
        start: toDate(e.start_date),
        end: toDate(e.end_date || e.start_date),
        allDay: true,
      })),
      ...calData.drives.map((d) => ({ title: d.title, type: 'drive', start: toDate(d.start_date), end: toDate(d.end_date), allDay: true })),
      ...calData.tasks.map((t) => ({
        title: `Study: ${t.title}`,
        type: 'study',
        start: toDate(t.scheduled_date),
        end: toDate(t.scheduled_date),
        allDay: true,
      })),
    ]
    if (filterType === 'academic') return combined.filter((x) => IMPORTANT.includes(x.type))
    if (filterType === 'career') return combined.filter((x) => x.type === 'drive')
    if (filterType === 'study') return combined.filter((x) => x.type === 'study')
    return combined
  }, [calData, filterType])

  // Class period (commencement -> last working day) from the saved calendar
  const period = useMemo(() => {
    if (!calData) return null
    const mine = calData.events.filter((e) => e.event_type === 'semester start or end' || COMMENCE_RE.test(e.title) || LWD_RE.test(e.title))
    const starts = mine.filter((e) => COMMENCE_RE.test(e.title)).map((e) => e.start_date).sort()
    const ends = mine.filter((e) => LWD_RE.test(e.title)).map((e) => e.end_date || e.start_date).sort()
    if (!starts.length || !ends.length) return starts.length ? { start: starts[0], end: null } : null
    const start = starts[0]
    const end = ends[ends.length - 1]
    const total = Math.max(1, daysFromToday(end) - daysFromToday(start))
    const elapsed = Math.min(total, Math.max(0, -daysFromToday(start)))
    const holidays = calData.events.filter((e) => ['holiday', 'fest'].includes(e.event_type) && e.start_date >= start && e.start_date <= end).length
    return { start, end, pct: Math.round((elapsed / total) * 100), left: Math.max(0, daysFromToday(end)), holidays, not_started: daysFromToday(start) > 0 }
  }, [calData])

  const upcoming = useMemo(() => {
    if (!calData) return []
    return calData.events
      .filter((e) => IMPORTANT.includes(e.event_type) && e.event_type !== 'semester start or end' && daysFromToday(e.start_date) >= 0)
      .sort((a, b) => a.start_date.localeCompare(b.start_date))
      .slice(0, 8)
  }, [calData])

  const addEvent = async (e) => {
    e.preventDefault()
    await api('/api/student/planning/calendar/events', { method: 'POST', body: form })
    setForm({ title: '', event_type: 'other', start_date: '', end_date: '', subject_code: '' })
    toast('Event added and planner updated')
    load()
  }

  const handleUpload = async (e) => {
    const file = e.target.files?.[0]
    if (!file) return
    setUploading(true)
    try {
      const fd = new FormData()
      fd.append('file', file)
      const res = await api('/api/student/planning/calendar/upload-preview', { method: 'POST', body: fd })
      setReview(res)
      const init = {}
      res.rows.forEach((r, i) => {
        init[i] = r.valid && r.in_window
      })
      setPicked(init)
    } catch (err) {
      toast(err.message)
    } finally {
      setUploading(false)
      e.target.value = ''
    }
  }

  const chosen = review ? review.rows.filter((r, i) => picked[i] && r.valid) : []

  const confirmReview = async () => {
    const res = await api('/api/student/planning/calendar/confirm', {
      method: 'POST',
      body: {
        events: chosen.map((r) => ({
          title: r.title,
          event_type: r.event_type,
          start_date: r.start_date,
          end_date: r.end_date,
          subject_code: r.subject_code,
        })),
      },
    })
    toast(res.why_changed)
    setReview(null)
    load()
  }

  const removeEvent = async (ev) => {
    if (ev.scope !== 'student' || !ev.id) {
      toast('College and study-plan items are managed automatically.')
      return
    }
    if (!confirm(`Delete "${ev.title}"?`)) return
    await api(`/api/student/planning/calendar/events/${ev.id}`, { method: 'DELETE' })
    toast('Deleted')
    load()
  }

  if (!user) return <Empty t="Calendar" d="Sign in to see your academic calendar, CIE dates, submissions and holidays." />
  if (!calData) return <div className="card">Loading your calendar...</div>

  return (
    <div className="grid gap-6">
      {/* 1. Class period summary */}
      <div className="card grid gap-3">
        {period?.end ? (
          <>
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <span className="text-xs font-bold uppercase tracking-wide mut">Class period</span>
                <h3 className="mb-0 mt-1">
                  {pretty(period.start)} → {pretty(period.end)}
                </h3>
                <small className="mut">
                  Commencement of classes to last working day · {period.holidays} holiday{period.holidays === 1 ? '' : 's'} in between
                </small>
              </div>
              <div className="text-right">
                <div className="big">{period.not_started ? `${daysFromToday(period.start)}d` : `${period.left}d`}</div>
                <small className="mut">{period.not_started ? 'until classes begin' : 'to last working day'}</small>
              </div>
            </div>
            <Bar pct={period.pct} color="var(--ac)" />
          </>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="mb-1">Upload your academic calendar</h3>
              <p className="mut text-sm mb-0">
                We start from the commencement of classes (the row marked with *), pick up every holiday, CIE and submission, and stop at
                the last working day.
              </p>
            </div>
            <label className="btn cursor-pointer">
              {uploading ? 'Reading...' : 'Choose file'}
              <input type="file" className="hidden" accept=".pdf,.png,.jpg,.jpeg,.ics,.csv" onChange={handleUpload} disabled={uploading} />
            </label>
          </div>
        )}
      </div>

      {/* 2. Calendar + side column */}
      <div className="grid lg:grid-cols-[1.8fr_1fr] gap-6 items-start">
        <div className="card grid gap-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="tabs mb-0">
              {[
                ['all', 'All'],
                ['academic', 'Academic'],
                ['career', 'Drives'],
                ['study', 'Study plan'],
              ].map(([k, lbl]) => (
                <button key={k} type="button" className={filterType === k ? 'on' : ''} onClick={() => setFilterType(k)}>
                  {lbl}
                </button>
              ))}
            </div>
            <a className="btn s g" href="/api/student/planning/calendar/export.ics" target="_blank" rel="noreferrer">
              Export .ics
            </a>
          </div>

          <Calendar
            localizer={localizer}
            events={events}
            views={['month', 'week']}
            popup
            style={{ height: 540 }}
            eventPropGetter={(e) => ({
              style: {
                background: TYPE_COLORS[e.type] || '#8a8fb8',
                color: ['internal test', 'theory exam', 'practical exam', 'lab exam', 'semester start or end'].includes(e.type) ? '#fff' : '#0e1a4f',
                border: '2px solid #0e1a4f',
                fontWeight: 600,
                fontSize: 12,
              },
            })}
            onSelectEvent={removeEvent}
          />

          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {LEGEND.map(([name, color]) => (
              <span key={name} className="flex items-center gap-1.5 text-xs font-semibold">
                <i className="inline-block w-3 h-3 rounded-sm border-2 border-[var(--bd)]" style={{ background: color }} />
                {name}
              </span>
            ))}
          </div>
        </div>

        <div className="grid gap-6">
          <div className="card grid gap-2">
            <h3 className="mb-0">Coming up</h3>
            {!upcoming.length && (
              <p className="mut text-sm mb-0">
                Nothing yet. Upload your academic calendar and your CIEs, submissions and holidays show up here.
              </p>
            )}
            {upcoming.map((e) => {
              const d = daysFromToday(e.start_date)
              const hot = ['internal test', 'theory exam', 'practical exam', 'lab exam', 'submission'].includes(e.event_type)
              return (
                <div key={e.id} className="clean-row">
                  <div className="flex-1 min-w-[120px]">
                    <b className="text-sm block">{e.title}</b>
                    <small className="mut">
                      {prettyShort(e.start_date)} · {TYPE_LABEL[e.event_type]}
                    </small>
                  </div>
                  <span className={`clean-chip ${hot && d <= 3 ? 'bad' : hot && d <= 7 ? 'warn' : ''}`}>{daysText(d)}</span>
                </div>
              )
            })}
          </div>

          <div className="card grid gap-2">
            <h3 className="mb-0">{period ? 'Replace calendar' : 'Upload calendar'}</h3>
            <p className="mut text-sm mb-1">PDF, photo, ICS or CSV. Crop out names and IDs first. The file is discarded after reading and you review every row.</p>
            <input type="file" accept=".pdf,.png,.jpg,.jpeg,.ics,.csv" onChange={handleUpload} disabled={uploading} />
            {uploading && <small className="mut">Reading your calendar...</small>}
          </div>

          <details className="card">
            <summary className="font-bold cursor-pointer">Add an event yourself</summary>
            <form className="grid gap-3 mt-3" onSubmit={addEvent}>
              <input type="text" required placeholder="Title (e.g. DBMS assignment 2)" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
              <select value={form.event_type} onChange={(e) => setForm({ ...form, event_type: e.target.value })}>
                {(calData.event_types || ['holiday', 'submission', 'internal test', 'theory exam', 'other']).map((t) => (
                  <option key={t}>{t}</option>
                ))}
              </select>
              <div className="grid grid-cols-2 gap-2">
                <label className="text-xs font-semibold">
                  Date
                  <input type="date" required value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
                </label>
                <label className="text-xs font-semibold">
                  Until (optional)
                  <input type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
                </label>
              </div>
              <input type="text" placeholder="Subject code (optional)" value={form.subject_code} onChange={(e) => setForm({ ...form, subject_code: e.target.value })} />
              <button className="btn">Save event</button>
            </form>
          </details>
        </div>
      </div>

      {/* 3. Review extracted calendar */}
      <Modal open={!!review} onClose={() => setReview(null)} title="Review your calendar">
        {review && (
          <div className="grid gap-4">
            <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-1">
              {review.window.commencement ? (
                <>
                  <b className="text-sm">
                    Classes: {pretty(review.window.commencement)}
                    {review.window.starred ? ' ★' : ''} → {review.window.last_working_day ? pretty(review.window.last_working_day) : 'last working day not found'}
                  </b>
                  {review.window.working_days != null && (
                    <small className="mut">
                      {review.window.working_days} working days · {review.window.holidays} holiday{review.window.holidays === 1 ? '' : 's'}
                      {review.dropped_before_commencement > 0 ? ` · ${review.dropped_before_commencement} earlier row(s) left out` : ''}
                    </small>
                  )}
                </>
              ) : (
                <b className="text-sm">{review.window_note || 'Could not find the commencement of classes.'}</b>
              )}
              {review.window.commencement && review.window_note && <small className="mut">{review.window_note}</small>}
              <small className="mut">Rows after the last working day (usually exams) are unticked. Tick any you want to keep.</small>
            </div>

            <div className="grid gap-1 max-h-[46vh] overflow-auto pr-1">
              {review.rows.map((r, i) => (
                <label key={i} className={`clean-row cursor-pointer ${!r.valid ? 'opacity-50' : !r.in_window ? 'opacity-70' : ''}`}>
                  <input type="checkbox" className="w-auto" checked={!!picked[i]} disabled={!r.valid} onChange={(e) => setPicked({ ...picked, [i]: e.target.checked })} />
                  <div className="flex-1 min-w-[140px]">
                    <input
                      type="text"
                      className="font-semibold"
                      value={r.title}
                      onChange={(e) => {
                        const rows = [...review.rows]
                        rows[i] = { ...r, title: e.target.value }
                        setReview({ ...review, rows })
                      }}
                    />
                    <small className="mut">
                      {r.start_written}
                      {r.end_date !== r.start_date ? ` to ${r.end_written}` : ''} · {TYPE_LABEL[r.event_type] || r.event_type}
                      {!r.in_window ? ' · after last working day' : ''}
                    </small>
                  </div>
                  {!r.valid && <span className="clean-chip bad">{r.errors[0]}</span>}
                  {r.valid && r.confidence === 'low' && <span className="clean-chip warn">check date</span>}
                </label>
              ))}
            </div>

            <div className="flex flex-wrap gap-2 justify-end">
              <button type="button" className="btn g" onClick={() => setReview(null)}>
                Cancel
              </button>
              <button type="button" className="btn" disabled={!chosen.length} onClick={confirmReview}>
                Save {chosen.length} event{chosen.length === 1 ? '' : 's'}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
