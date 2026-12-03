import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { AIBox, Bar, Empty } from '../ui'

const TYPE_LABEL = {
  'internal test': 'CIE',
  submission: 'Submission',
  'theory exam': 'Exam',
  'practical exam': 'Practical',
  'lab exam': 'Lab exam',
  'project review': 'Review',
}

const daysText = (n) => (n === 0 ? 'Today' : n === 1 ? 'Tomorrow' : `in ${n} days`)
const prettyDate = (iso) =>
  new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short' })

function Tile({ label, value, sub, pct, to, toLabel }) {
  return (
    <div className="card grid gap-2 content-start">
      <span className="text-xs font-bold uppercase tracking-wide mut">{label}</span>
      <div className="big">{value}</div>
      {pct != null && <Bar pct={pct} color="var(--ok)" />}
      {sub && <p className="mut text-sm mb-0">{sub}</p>}
      {to && (
        <Link to={to} className="text-sm font-bold underline">
          {toLabel}
        </Link>
      )}
    </div>
  )
}

export function HomePage() {
  const { user, toast } = useApp()
  const [dash, setDash] = useState(null)
  const [fit, setFit] = useState(null)
  const [error, setError] = useState('')
  const [newTask, setNewTask] = useState('')
  const [newKind, setNewKind] = useState('academic')

  const load = async () => {
    if (!user) return
    try {
      const [d, dr] = await Promise.all([
        api('/api/student/planning/dashboard'),
        api('/api/student/career/drives').catch(() => null),
      ])
      setDash(d)
      setFit(dr?.campus_fit || null)
      setError('')
    } catch (ex) {
      setError(ex.message || 'Could not load your dashboard.')
    }
  }

  useEffect(() => {
    load()
  }, [user])

  if (!user) {
    return (
      <Empty
        t="Welcome to Lakshya AI"
        d="Academic and Career Balance Planner. Sign in to open your workspace."
      />
    )
  }
  if (error) return <Empty t="Could not load your dashboard" d={error} />
  if (!dash) return <div className="card">Loading your dashboard...</div>

  const { balance: bal, progress: pr } = dash
  const chapterPct = pr.chapters_total ? Math.round((pr.chapters_done / pr.chapters_total) * 100) : null
  const weekPct = pr.week_tasks_total ? Math.round((pr.week_tasks_done / pr.week_tasks_total) * 100) : null
  const nextDate = dash.upcoming_deadlines?.[0]

  const checkin = async (task, status) => {
    const res = await api(`/api/student/planning/tasks/${task.id}/checkin`, { method: 'PUT', body: { status } })
    toast(res.note || (status === 'done' ? 'Marked done' : 'Marked missed'))
    load()
  }

  const addTask = async (e) => {
    e.preventDefault()
    if (!newTask.trim()) return
    await api('/api/student/planning/tasks', {
      method: 'POST',
      body: { title: newTask.trim(), kind: newKind, duration_minutes: 60 },
    })
    setNewTask('')
    toast('Task added')
    load()
  }

  const regen = async () => {
    const res = await api('/api/student/planning/roadmap/generate', { method: 'POST' })
    toast(`Added ${res.generated_tasks} tasks for this week`)
    load()
  }

  return (
    <div className="grid gap-6">
      {bal.clash_warning && (
        <div className="alert flex flex-wrap justify-between items-center gap-2">
          <span>
            <b>Busy week:</b> {bal.note}
          </span>
          <Link to="/day" className="underline font-bold">
            See daily plan
          </Link>
        </div>
      )}

      {/* 1. Three real numbers */}
      <div className="grid g3">
        <Tile
          label="Chapters completed"
          value={chapterPct == null ? '—' : `${chapterPct}%`}
          pct={chapterPct}
          sub={pr.chapters_total ? `${pr.chapters_done} of ${pr.chapters_total} chapters` : 'No chapters published yet'}
          to="/study"
          toLabel="Open Study"
        />
        <Tile
          label="This week's tasks"
          value={weekPct == null ? '—' : `${weekPct}%`}
          pct={weekPct}
          sub={pr.week_tasks_total ? `${pr.week_tasks_done} of ${pr.week_tasks_total} done` : 'No tasks planned this week'}
        />
        <Tile
          label="Next date"
          value={nextDate ? daysText(nextDate.days_left) : '—'}
          sub={
            nextDate
              ? `${TYPE_LABEL[nextDate.event_type] || 'Event'} · ${nextDate.title} · ${prettyDate(nextDate.date)}`
              : 'Upload your academic calendar to see CIEs, submissions and exams'
          }
          to={nextDate ? undefined : '/calendar'}
          toLabel="Open Calendar"
        />
      </div>

      {/* 2. Tasks and dates side by side */}
      <div className="grid g2">
        <div className="card grid gap-3 content-start">
          <div className="flex justify-between items-center gap-2 flex-wrap">
            <h3 className="mb-0">Today&apos;s tasks</h3>
            <button type="button" className="btn s g" onClick={regen}>
              Plan my week
            </button>
          </div>

          {!dash.today_tasks.length && (
            <p className="mut text-sm mb-0">Nothing planned for today. Add a task below or tap &quot;Plan my week&quot;.</p>
          )}
          {dash.today_tasks.map((t) => (
            <div key={t.id} className={`clean-row ${t.status === 'done' ? 'opacity-60' : ''}`}>
              <div className="flex-1 min-w-[140px]">
                <b className={`text-sm block ${t.status === 'done' ? 'line-through' : ''}`}>{t.title}</b>
                <small className="mut">
                  {t.duration_minutes} min · {t.kind === 'career' ? 'Career' : t.kind === 'learning' ? 'Self-learning' : 'Academic'}
                  {t.status !== 'pending' ? ` · ${t.status}` : ''}
                </small>
              </div>
              {t.status === 'pending' && (
                <div className="flex gap-1.5">
                  <button type="button" className="btn s" onClick={() => checkin(t, 'done')}>
                    Done
                  </button>
                  <button type="button" className="btn s g" onClick={() => checkin(t, 'missed')}>
                    Missed
                  </button>
                </div>
              )}
            </div>
          ))}

          <form className="flex flex-wrap gap-2 pt-3 border-t border-dashed border-[var(--ln)]" onSubmit={addTask}>
            <input
              type="text"
              className="flex-1 min-w-[160px]"
              placeholder="Add a task"
              value={newTask}
              onChange={(e) => setNewTask(e.target.value)}
            />
            <select className="w-auto" value={newKind} onChange={(e) => setNewKind(e.target.value)}>
              <option value="academic">Academic</option>
              <option value="career">Career</option>
            </select>
            <button className="btn s">Add</button>
          </form>
        </div>

        <div className="card grid gap-3 content-start">
          <div className="flex justify-between items-center gap-2">
            <h3 className="mb-0">Upcoming dates</h3>
            <Link to="/calendar" className="text-sm font-bold underline">
              Calendar
            </Link>
          </div>
          {!dash.upcoming_deadlines.length ? (
            <p className="mut text-sm mb-0">
              {dash.has_calendar
                ? 'No upcoming CIEs, submissions or exams in your calendar.'
                : 'Nothing yet. Upload your academic calendar and your CIE dates, assignment submissions and exams will appear here.'}
            </p>
          ) : (
            dash.upcoming_deadlines.map((e) => (
              <div key={e.id} className="clean-row">
                <div className="flex-1 min-w-[140px]">
                  <b className="text-sm block">{e.title}</b>
                  <small className="mut">
                    {prettyDate(e.date)}
                    {e.subject_code ? ` · ${e.subject_code}` : ''}
                  </small>
                </div>
                <span className={`clean-chip ${e.days_left <= 3 ? 'bad' : e.days_left <= 7 ? 'warn' : ''}`}>
                  {TYPE_LABEL[e.event_type] || 'Event'} · {daysText(e.days_left)}
                </span>
              </div>
            ))
          )}
        </div>
      </div>

      {/* 3. Secondary info, compact */}
      <div className="grid g2">
        {dash.priority_subjects?.length > 0 && (
          <div className="card grid gap-2 content-start">
            <h3 className="mb-0">Subject priorities</h3>
            <small className="mut">Set by your admin</small>
            {dash.priority_subjects.map((sb) => (
              <div key={sb.id} className="clean-row">
                <span className="flex-1 text-sm font-semibold">
                  {sb.code} · {sb.name}
                </span>
                <span className={`clean-chip ${sb.priority >= 8 ? 'bad' : sb.priority >= 5 ? 'warn' : 'ok'}`}>
                  {sb.priority}/10
                </span>
              </div>
            ))}
          </div>
        )}

        <div className="grid gap-6 content-start">
          <div className="card grid gap-2">
            <h3 className="mb-0">Study / career split</h3>
            <small className="mut">Suggested from your calendar and campus drives</small>
            <div className="flex justify-between text-sm font-semibold">
              <span>Academic {bal.academic_pct}%</span>
              <span>Career {bal.career_pct}%</span>
            </div>
            <Bar pct={bal.academic_pct} />
            {!bal.clash_warning && <p className="mut text-sm mb-0">{bal.note}</p>}
          </div>

          {dash.next_drive && (
            <div className="card grid gap-1">
              <h3 className="mb-0">Next campus drive</h3>
              <b>{dash.next_drive.company}</b>
              <small className="mut">
                {dash.next_drive.role} · {prettyDate(dash.next_drive.drive_date)} · {daysText(dash.next_drive.days_left)}
              </small>
            </div>
          )}
        </div>
      </div>

      {fit && fit.total_drives > 0 && (
        <div className="card grid gap-3">
          <h3 className="mb-0">Campus fit</h3>
          <div className="grid g3">
            <div>
              <div className="big">{fit.total_drives}</div>
              <span className="mut text-sm">drives at your college</span>
            </div>
            <div>
              <div className="big">{fit.goal_matches}</div>
              <span className="mut text-sm">match your goal</span>
            </div>
            <div>
              <div className="big">{fit.package_matches}</div>
              <span className="mut text-sm">meet target package</span>
            </div>
          </div>
          <AIBox text={fit.summary} label={fit.label} targetType="ai_answer" />
        </div>
      )}
    </div>
  )
}
