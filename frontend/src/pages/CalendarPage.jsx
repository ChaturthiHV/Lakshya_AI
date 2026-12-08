import { useEffect, useState, useMemo } from 'react'
import { Calendar, dateFnsLocalizer } from 'react-big-calendar'
import 'react-big-calendar/lib/css/react-big-calendar.css'
import { format, parse, startOfWeek, getDay } from 'date-fns'
import { enIN } from 'date-fns/locale'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, Empty, Icon, Modal } from '../ui'

const localizer = dateFnsLocalizer({
  format,
  parse,
  startOfWeek: (d) => startOfWeek(d, { weekStartsOn: 1 }),
  getDay,
  locales: { 'en-IN': enIN },
})

const TYPE_COLORS = {
  holiday: '#059669',
  fest: '#059669',
  'theory exam': '#dc2626',
  'internal test': '#dc2626',
  'practical exam': '#dc2626',
  'lab exam': '#dc2626',
  submission: '#d97706',
  'project review': '#d97706',
  'semester start or end': '#2563eb',
  drive: '#7c3aed',
  study: '#64748b',
}

const LEGEND = [
  ['Holiday', '#059669'],
  ['CIE / exam', '#dc2626'],
  ['Submission', '#d97706'],
  ['Class period', '#2563eb'],
  ['Campus drive', '#7c3aed'],
  ['Study plan', '#64748b'],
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

const TYPE_ICON = {
  holiday: 'sun',
  fest: 'sparkles',
  'internal test': 'clipboard',
  'theory exam': 'cap',
  'practical exam': 'flask',
  'lab exam': 'flask',
  submission: 'upload',
  'project review': 'compass',
  'semester start or end': 'flag',
}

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
  const [editing, setEditing] = useState(null) // saved event being edited
  const [showAll, setShowAll] = useState(false)
  const [advisor, setAdvisor] = useState(null)
  const [advisorBusy, setAdvisorBusy] = useState(false)
  const [applyingId, setApplyingId] = useState('')

  const loadAdvisor = async (force = false) => {
    setAdvisorBusy(true)
    try {
      const url = force
        ? '/api/student/planning/calendar/ai-suggestions?refresh=true'
        : '/api/student/planning/calendar/ai-suggestions?fast=true'
      const res = await api(url, { method: force ? 'POST' : 'GET' })
      setAdvisor(res)
    } catch {
      /* optional advisor */
    } finally {
      setAdvisorBusy(false)
    }
  }

  const applySuggestion = async (s) => {
    if (!s.action_type) return
    setApplyingId(s.id)
    try {
      const res = await api('/api/student/planning/calendar/ai-suggestions/apply', {
        method: 'POST',
        body: { action_type: s.action_type, action_payload: s.action_payload || {} },
      })
      toast(res.note || 'Suggestion applied!')
      await Promise.all([load(), loadAdvisor(false)])
    } catch (err) {
      toast(err.message)
    } finally {
      setApplyingId('')
    }
  }

  const load = async () => {
    if (!user) return
    setCalData(await api('/api/student/planning/calendar'))
  }

  useEffect(() => {
    load()
    if (user) loadAdvisor(false)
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
      if (!res.rows.length) {
        toast((res.notes && res.notes[0]) || 'No calendar events found in that file')
        return
      }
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

  // Click an event on the calendar (or "Edit" in a list) to change or delete it.
  const openEdit = (ev) => {
    const src = ev.start_date ? ev : calData.events.find((x) => x.id === ev.id && x.scope === 'student')
    if (!src || src.scope !== 'student' || !src.id) {
      toast('College and study-plan items are managed automatically.')
      return
    }
    setEditing({
      id: src.id,
      title: src.title,
      event_type: src.event_type,
      start_date: src.start_date,
      end_date: src.end_date && src.end_date !== src.start_date ? src.end_date : '',
      subject_code: src.subject_code || '',
    })
  }

  const saveEdit = async () => {
    try {
      await api(`/api/student/planning/calendar/events/${editing.id}`, {
        method: 'PUT',
        body: {
          title: editing.title,
          event_type: editing.event_type,
          start_date: editing.start_date,
          end_date: editing.end_date || editing.start_date,
          subject_code: editing.subject_code.trim() || null,
        },
      })
      toast('Event updated')
      setEditing(null)
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const removeEvent = async () => {
    if (!confirm(`Delete "${editing.title}"?`)) return
    await api(`/api/student/planning/calendar/events/${editing.id}`, { method: 'DELETE' })
    toast('Deleted')
    setEditing(null)
    load()
  }

  if (!user) return <Empty t="Calendar" d="Sign in to see your academic calendar, CIE dates, submissions and holidays." />
  if (!calData) return <div className="card">Loading your calendar...</div>

  return (
    <div className="grid gap-5 pro">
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
            <Bar pct={period.pct} color="#14b8c9" />
          </>
        ) : (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h3 className="mb-1">Upload your academic calendar</h3>
              <p className="mut text-sm mb-0">
                We start from the commencement of classes, pick up every holiday, CIE and submission, and stop at the last working day.
                A date marked with * or printed in bold is read as a holiday.
              </p>
            </div>
            <label className="btn cursor-pointer">
              {uploading ? 'Reading...' : 'Choose file'}
              <input type="file" className="hidden" accept=".pdf,.docx,.xlsx,.xls,.csv,.ics,.png,.jpg,.jpeg,.webp,.heic,.heif,image/*" onChange={handleUpload} disabled={uploading} />
            </label>
          </div>
        )}
      </div>

      {/* At-a-glance counts */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        {[
          ['sun', 'Holidays ahead', calData.events.filter((e) => ['holiday', 'fest'].includes(e.event_type) && daysFromToday(e.start_date) >= 0).length, TYPE_COLORS.holiday],
          ['clipboard', 'CIEs and exams ahead', calData.events.filter((e) => ['internal test', 'theory exam', 'practical exam', 'lab exam'].includes(e.event_type) && daysFromToday(e.start_date) >= 0).length, TYPE_COLORS['theory exam']],
          ['upload', 'Submissions ahead', calData.events.filter((e) => ['submission', 'project review'].includes(e.event_type) && daysFromToday(e.start_date) >= 0).length, TYPE_COLORS.submission],
          ['briefcase', 'Campus drives', calData.drives.filter((d) => d.start_date && daysFromToday(d.start_date) >= 0).length, TYPE_COLORS.drive],
        ].map(([ico, lbl, n, accent]) => (
          <div key={lbl} className="stat">
            <Icon name={ico} size={20} style={{ color: accent }} />
            <div>
              <b className="stat-v">{n}</b>
              <div className="stat-l">{lbl}</div>
            </div>
          </div>
        ))}
      </div>

      {/* 2. Calendar + side column */}
      <div className="grid xl:grid-cols-[minmax(0,1.8fr)_minmax(0,1fr)] gap-6 items-start">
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

          <div className="cal-scroll">
          <Calendar
            localizer={localizer}
            events={events}
            views={['month', 'week']}
            style={{ height: 700 }}
            popup
            showAllEvents={false}
            dayLayoutAlgorithm="no-overlap"
            eventPropGetter={(e) => ({
              style: {
                background: TYPE_COLORS[e.type] || '#8a8fb8',
                color: '#fff',
                border: 'none',
                fontWeight: 600,
                fontSize: 12,
              },
            })}
            onSelectEvent={openEdit}
          />
          </div>

          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {LEGEND.map(([name, color]) => (
              <span key={name} className="legend-chip">
                <i className="inline-block w-2.5 h-2.5 rounded-sm" style={{ background: color }} />
                {name}
              </span>
            ))}
          </div>
        </div>

        <div className="grid gap-6">
          <div className="card grid gap-3" style={{ borderLeft: '6px solid var(--ac)' }}>
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="mb-0">AI Calendar Advisor</h3>
                <small className="mut">Analyzes your exams, weak subjects, drives, sleep, commute & overload</small>
              </div>
              <button type="button" className="btn s g" disabled={advisorBusy} onClick={() => loadAdvisor(true)}>
                {advisorBusy ? 'Checking...' : 'Refresh'}
              </button>
            </div>
            {!advisor ? (
              <small className="mut">{advisorBusy ? 'Scanning your calendar and workload...' : 'Tap Refresh to get personalized calendar suggestions.'}</small>
            ) : (
              <>
                <p className="text-sm mb-0">{advisor.summary}</p>
                {(advisor.problems || []).length > 0 && (
                  <div className="flex flex-wrap gap-1.5">
                    {advisor.problems.map((p) => (
                      <span key={p.id} className={`clean-chip ${p.severity === 'high' ? 'bad' : p.severity === 'medium' ? 'warn' : ''}`} title={p.detail}>
                        {p.title}
                      </span>
                    ))}
                  </div>
                )}
                <div className="grid gap-2">
                  {(advisor.suggestions || []).map((s) => (
                    <div key={s.id} className="p-2.5 rounded-xl border-2 border-[var(--ln)] bg-[var(--pa)] grid gap-1.5">
                      <div className="flex items-start justify-between gap-2">
                        <b className="text-sm">{s.title}</b>
                        <span className={`clean-chip ${s.severity === 'high' ? 'bad' : s.severity === 'medium' ? 'warn' : 'ok'}`}>{s.category}</span>
                      </div>
                      <small className="mut">{s.reason}</small>
                      {s.action_type && (
                        <div>
                          <button type="button" className="btn s" disabled={applyingId === s.id} onClick={() => applySuggestion(s)}>
                            {applyingId === s.id ? 'Applying...' : s.action_label || 'Apply suggestion'}
                          </button>
                        </div>
                      )}
                    </div>
                  ))}
                </div>
                <small className="mut">{advisor.label}</small>
              </>
            )}
          </div>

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
                <div key={e.id} className="clean-row cursor-pointer" onClick={() => openEdit(e)} title={e.scope === 'student' ? 'Click to edit' : undefined} style={{ borderLeft: `8px solid ${TYPE_COLORS[e.event_type] || '#8a8fb8'}`, background: 'var(--pa)' }}>
                  <Icon name={TYPE_ICON[e.event_type] || 'pin'} size={22} style={{ color: TYPE_COLORS[e.event_type] || '#8a8fb8' }} />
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
            <p className="mut text-sm mb-1">PDF, Word, Excel, CSV, ICS, or a photo/scan (printed or handwritten). Crop out names and IDs first. The file is discarded after reading and you review every row.</p>
            <input type="file" accept=".pdf,.docx,.xlsx,.xls,.csv,.ics,.png,.jpg,.jpeg,.webp,.heic,.heif,image/*" onChange={handleUpload} disabled={uploading} />
            {uploading && <small className="mut">Reading your calendar...</small>}
          </div>

          <details className="card" open={showAll} onToggle={(e) => setShowAll(e.currentTarget.open)}>
            <summary className="font-bold cursor-pointer">My saved events ({calData.events.filter((e) => e.scope === 'student').length})</summary>
            <div className="grid gap-1 mt-3 max-h-80 overflow-auto pr-1">
              {calData.events
                .filter((e) => e.scope === 'student')
                .sort((a, b) => a.start_date.localeCompare(b.start_date))
                .map((e) => (
                  <div key={e.id} className="clean-row">
                    <div className="flex-1 min-w-[120px]">
                      <b className="text-sm block">{e.title}</b>
                      <small className="mut">
                        {pretty(e.start_date)}
                        {e.end_date && e.end_date !== e.start_date ? ` to ${pretty(e.end_date)}` : ''} · {TYPE_LABEL[e.event_type] || e.event_type}
                      </small>
                    </div>
                    <button type="button" className="btn s g" onClick={() => openEdit(e)}>
                      Edit
                    </button>
                  </div>
                ))}
              {!calData.events.some((e) => e.scope === 'student') && <p className="mut text-sm mb-0">No saved events yet.</p>}
            </div>
          </details>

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

      {/* Edit a saved event */}
      <Modal open={!!editing} onClose={() => setEditing(null)} title="Edit event">
        {editing && (
          <div className="grid gap-3">
            <label className="text-xs font-semibold">
              Title
              <input type="text" value={editing.title} onChange={(e) => setEditing({ ...editing, title: e.target.value })} />
            </label>
            <label className="text-xs font-semibold">
              Type
              <select value={editing.event_type} onChange={(e) => setEditing({ ...editing, event_type: e.target.value })}>
                {(calData.event_types || Object.keys(TYPE_LABEL)).map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </label>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs font-semibold">
                Starting date
                <input type="date" value={editing.start_date} onChange={(e) => setEditing({ ...editing, start_date: e.target.value })} />
              </label>
              <label className="text-xs font-semibold">
                Ending date <span className="mut font-normal">(optional)</span>
                <input type="date" value={editing.end_date} min={editing.start_date || undefined} onChange={(e) => setEditing({ ...editing, end_date: e.target.value })} />
              </label>
            </div>
            <label className="text-xs font-semibold">
              Subject code (optional)
              <input type="text" value={editing.subject_code} onChange={(e) => setEditing({ ...editing, subject_code: e.target.value })} />
            </label>
            <div className="flex flex-wrap gap-2 justify-between">
              <button type="button" className="btn g" onClick={removeEvent}>
                Delete
              </button>
              <div className="flex gap-2">
                <button type="button" className="btn g" onClick={() => setEditing(null)}>
                  Cancel
                </button>
                <button type="button" className="btn" disabled={!editing.title.trim() || !editing.start_date} onClick={saveEdit}>
                  Save changes
                </button>
              </div>
            </div>
          </div>
        )}
      </Modal>

      {/* 3. Review extracted calendar */}
      <Modal open={!!review} onClose={() => setReview(null)} title="Review your calendar">
        {review && (
          <div className="grid gap-4">
            <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-1">
              {review.window.commencement ? (
                <>
                  <b className="text-sm">
                    Classes: {pretty(review.window.commencement)}
                    {review.window.starred ? ' *' : ''} → {review.window.last_working_day ? pretty(review.window.last_working_day) : 'last working day not found'}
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
              {(review.notes || []).map((n, i) => (
                <small key={i} className="mut">
                  {n}
                </small>
              ))}
              <small className="mut">Rows after the last working day (usually exams) are unticked. Tick any you want to keep.</small>
            </div>

            <div className="grid gap-2 max-h-[50vh] overflow-auto pr-1">
              {review.rows.map((r, i) => {
                const patchRow = (patch) => {
                  const rows = [...review.rows]
                  const nr = { ...r, ...patch }
                  const errs = []
                  if (!nr.title.trim()) errs.push('Add a title')
                  if (!nr.start_date) errs.push('Start date needed')
                  if (nr.start_date && nr.end_date && nr.end_date < nr.start_date) errs.push('End date is before start date')
                  nr.errors = errs
                  nr.valid = errs.length === 0
                  if (nr.valid) nr.confidence = 'high'
                  rows[i] = nr
                  setReview({ ...review, rows })
                  setPicked((p) => ({ ...p, [i]: nr.valid }))
                }
                return (
                  <div key={i} className={`p-2.5 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2 ${!r.valid ? 'opacity-80' : !r.in_window ? 'opacity-70' : ''}`}>
                    <div className="flex items-center gap-2">
                      <input type="checkbox" className="w-auto" checked={!!picked[i]} disabled={!r.valid} onChange={(e) => setPicked({ ...picked, [i]: e.target.checked })} />
                      <input type="text" className="font-semibold flex-1" value={r.title} onChange={(e) => patchRow({ title: e.target.value })} />
                    </div>
                    <div className="grid grid-cols-2 sm:grid-cols-[1fr_1fr_1fr] gap-2 items-end">
                      <label className="text-xs font-semibold">
                        Starting date
                        <input type="date" value={r.start_date || ''} onChange={(e) => patchRow({ start_date: e.target.value, end_date: r.end_date && r.end_date < e.target.value ? '' : r.end_date })} />
                      </label>
                      <label className="text-xs font-semibold">
                        Ending date <span className="mut font-normal">(optional)</span>
                        <input type="date" value={r.end_date && r.end_date !== r.start_date ? r.end_date : ''} min={r.start_date || undefined} onChange={(e) => patchRow({ end_date: e.target.value || r.start_date })} />
                      </label>
                      <label className="text-xs font-semibold col-span-2 sm:col-span-1">
                        Type
                        <select value={r.event_type} onChange={(e) => patchRow({ event_type: e.target.value })}>
                          {(calData.event_types || Object.keys(TYPE_LABEL)).map((t) => (
                            <option key={t} value={t}>
                              {t}
                            </option>
                          ))}
                        </select>
                      </label>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      {!r.in_window && <span className="clean-chip">after last working day</span>}
                      {r.valid && r.confidence === 'low' && <span className="clean-chip warn">check the date</span>}
                      {!r.valid && r.errors.map((er, k) => (
                        <span key={k} className="clean-chip bad">
                          {er}
                        </span>
                      ))}
                    </div>
                  </div>
                )
              })}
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
