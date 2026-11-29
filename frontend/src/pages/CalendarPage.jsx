import { useEffect, useState, useMemo } from 'react'
import { Calendar, dateFnsLocalizer } from 'react-big-calendar'
import 'react-big-calendar/lib/css/react-big-calendar.css'
import { format, parse, startOfWeek, getDay } from 'date-fns'
import { enIN } from 'date-fns/locale'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Empty, Modal } from '../ui'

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
  drive: '#2f4bff',
  study: '#8097ff',
}

export function CalendarPage() {
  const { user, toast } = useApp()
  const [calData, setCalData] = useState(null)
  const [filterType, setFilterType] = useState('all')
  const [form, setForm] = useState({ title: '', event_type: 'other', start_date: '', end_date: '', subject_code: '' })
  const [reviewRows, setReviewRows] = useState(null)
  const [uploading, setUploading] = useState(false)

  const load = async () => {
    if (!user) return
    const res = await api('/api/student/planning/calendar')
    setCalData(res)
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
        start: new Date(e.start_date),
        end: new Date(e.end_date || e.start_date),
        allDay: true,
      })),
      ...calData.exams.map((e) => ({
        title: e.title,
        type: 'theory exam',
        start: new Date(e.start_date),
        end: new Date(e.end_date),
        allDay: true,
      })),
      ...calData.drives.map((d) => ({
        title: d.title,
        type: 'drive',
        start: new Date(d.start_date),
        end: new Date(d.end_date),
        allDay: true,
      })),
      ...calData.tasks.map((t) => ({
        title: `Study: ${t.title}`,
        type: 'study',
        start: new Date(t.scheduled_date),
        end: new Date(t.scheduled_date),
        allDay: true,
      })),
    ]
    if (filterType === 'all') return combined
    if (filterType === 'academic') return combined.filter((x) => ['theory exam', 'internal test', 'submission', 'holiday'].includes(x.type))
    if (filterType === 'career') return combined.filter((x) => x.type === 'drive')
    if (filterType === 'study') return combined.filter((x) => x.type === 'study')
    return combined
  }, [calData, filterType])

  const addEvent = async (e) => {
    e.preventDefault()
    await api('/api/student/planning/calendar/events', { method: 'POST', body: form })
    setForm({ title: '', event_type: 'other', start_date: '', end_date: '', subject_code: '' })
    toast('Event added & planner updated')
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
      setReviewRows(res.rows)
    } catch (err) {
      toast(err.message)
    } finally {
      setUploading(false)
    }
  }

  const confirmReview = async () => {
    const valid = reviewRows.filter((r) => r.valid)
    const res = await api('/api/student/planning/calendar/confirm', {
      method: 'POST',
      body: {
        events: valid.map((r) => ({
          title: r.title,
          event_type: r.event_type,
          start_date: r.start_date,
          end_date: r.end_date,
          subject_code: r.subject_code,
        })),
      },
    })
    toast(res.why_changed)
    setReviewRows(null)
    load()
  }

  const removeEvent = async (ev) => {
    if (ev.scope !== 'student' || !ev.id) {
      toast('College & roadmap events are managed automatically.')
      return
    }
    if (!confirm(`Delete "${ev.title}"?`)) return
    await api(`/api/student/planning/calendar/events/${ev.id}`, { method: 'DELETE' })
    toast('Deleted event')
    load()
  }

  if (!user) return <Empty t="Calendar" d="Sign in to view your college calendar, exam/drive dates, and upload personal calendars." />

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="tabs mb-0">
          {[
            ['all', 'All events'],
            ['academic', 'Academic'],
            ['career', 'Career drives'],
            ['study', 'Study roadmap'],
          ].map(([k, lbl]) => (
            <button key={k} type="button" className={filterType === k ? 'on' : ''} onClick={() => setFilterType(k)}>
              {lbl}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <a className="btn s g" href="/api/student/planning/calendar/export.ics" target="_blank" rel="noreferrer">
            Export .ICS
          </a>
        </div>
      </div>

      <div className="grid lg:grid-cols-[2fr_1fr] gap-6 items-start">
        <div className="card">
          <Calendar
            localizer={localizer}
            events={events}
            views={['month', 'week', 'day']}
            style={{ height: 560 }}
            eventPropGetter={(e) => ({
              style: {
                background: TYPE_COLORS[e.type] || '#8a8fb8',
                color: '#0e1a4f',
                border: '2px solid #0e1a4f',
                fontWeight: 600,
              },
            })}
            onSelectEvent={removeEvent}
          />
          <small className="mut block mt-2">
            College calendar, exam dates, drives, and study sessions appear together. Click your own event to delete it.
          </small>
        </div>

        <div className="grid gap-6">
          <div className="card">
            <h3>Upload academic calendar</h3>
            <p className="mut text-sm mb-3">
              PDF, photo, ICS, or CSV. Crop out names/IDs first. Files are discarded after extraction; you review every row.
            </p>
            <input type="file" accept=".pdf,.png,.jpg,.jpeg,.ics,.csv" onChange={handleUpload} disabled={uploading} />
          </div>

          <form className="card grid gap-3" onSubmit={addEvent}>
            <h3 className="mb-0">Add manual / personal event</h3>
            <input type="text" required placeholder="Title (e.g. Family trip)" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            <select value={form.event_type} onChange={(e) => setForm({ ...form, event_type: e.target.value })}>
              {(calData?.event_types || ['holiday', 'submission', 'internal test', 'theory exam', 'other']).map((t) => (
                <option key={t}>{t}</option>
              ))}
            </select>
            <label className="text-xs font-semibold">
              Start date
              <input type="date" required value={form.start_date} onChange={(e) => setForm({ ...form, start_date: e.target.value })} />
            </label>
            <label className="text-xs font-semibold">
              End date (optional)
              <input type="date" value={form.end_date} onChange={(e) => setForm({ ...form, end_date: e.target.value })} />
            </label>
            <input type="text" placeholder="Subject code (optional, e.g. BCS403)" value={form.subject_code} onChange={(e) => setForm({ ...form, subject_code: e.target.value })} />
            <button className="btn">Save event</button>
          </form>
        </div>
      </div>

      <Modal open={!!reviewRows} onClose={() => setReviewRows(null)} title="Review & Confirm Extracted Events">
        {reviewRows && (
          <div className="grid gap-3">
            <p className="mut text-xs">
              Dates are written out clearly (e.g. 3 December 2026) because DD/MM is ambiguous. Invalid rows are flagged.
            </p>
            <table>
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Type</th>
                  <th>Start</th>
                  <th>Status</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {reviewRows.map((r, i) => (
                  <tr key={i}>
                    <td>
                      <input
                        type="text"
                        value={r.title}
                        onChange={(e) => {
                          const copy = [...reviewRows]
                          copy[i] = { ...r, title: e.target.value }
                          setReviewRows(copy)
                        }}
                      />
                    </td>
                    <td>{r.event_type}</td>
                    <td>{r.start_written}</td>
                    <td>
                      <span className={`chip ${r.valid ? (r.confidence === 'low' ? 'warn' : 'ok') : 'bad'}`}>
                        {r.valid ? r.confidence : r.errors.join(', ')}
                      </span>
                    </td>
                    <td>
                      <button
                        type="button"
                        className="btn s r"
                        onClick={() => setReviewRows(reviewRows.filter((_, idx) => idx !== i))}
                      >
                        Drop
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="flex gap-2">
              <button type="button" className="btn" onClick={confirmReview}>
                Confirm & save valid rows
              </button>
              <button type="button" className="btn g" onClick={() => setReviewRows(null)}>
                Cancel
              </button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
