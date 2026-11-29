import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { PieChart, Pie, Cell, ResponsiveContainer } from 'recharts'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Stat, AIBox, Empty } from '../ui'

export function HomePage() {
  const { user, toast } = useApp()
  const [dash, setDash] = useState(null)
  const [fit, setFit] = useState(null)
  const [overrideMode, setOverrideMode] = useState(null)
  const [newTask, setNewTask] = useState('')
  const [newKind, setNewKind] = useState('academic')

  const load = async () => {
    if (!user) return
    const [d, dr] = await Promise.all([
      api('/api/student/planning/dashboard'),
      api('/api/student/career/drives').catch(() => null),
    ])
    setDash(d)
    setFit(dr?.campus_fit || null)
  }

  useEffect(() => {
    load()
  }, [user])

  if (!user) {
    return (
      <Empty
        t="Welcome to Lakshya AI"
        d="Academic and Career Balance Planner. Click 'Sign in / Demo' in the top bar to open the seeded student or admin workspace."
      />
    )
  }
  if (!dash) return <div className="card">Loading your balanced plan...</div>

  const bal = dash.balance || { academic_pct: 60, career_pct: 40, mode: 'normal', clash_warning: false, note: '' }
  const activeAc = overrideMode === 'exam' ? 75 : overrideMode === 'normal' ? 60 : bal.academic_pct
  const activeCa = 100 - activeAc
  const pieData = [
    { name: 'Academic', value: activeAc },
    { name: 'Career', value: activeCa },
  ]

  const checkin = async (task, status) => {
    const res = await api(`/api/student/planning/tasks/${task.id}/checkin`, {
      method: 'PUT',
      body: { status },
    })
    toast(res.note || (status === 'done' ? 'Checked in: Done' : `Updated: ${status}`))
    load()
  }

  const togglePin = async (task) => {
    await api(`/api/student/planning/tasks/${task.id}/pin`, { method: 'PUT' })
    toast(task.pinned ? 'Task unpinned' : 'Task pinned (never auto-moved)')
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
    toast(`Generated ${res.generated_tasks} balanced tasks for this week`)
    load()
  }

  return (
    <div className="grid gap-6">
      {bal.clash_warning && (
        <div className="alert flex flex-wrap justify-between items-center gap-2">
          <span>
            <b>Clash warning:</b> {bal.note}
          </span>
          <Link to="/day" className="underline font-bold">
            See daily plan
          </Link>
        </div>
      )}

      <div className="card hero">
        <div className="w-[210px] h-[210px] relative">
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={pieData}
                dataKey="value"
                innerRadius={64}
                outerRadius={92}
                startAngle={90}
                endAngle={-270}
                stroke="none"
              >
                <Cell fill="#8fa2ff" />
                <Cell fill="#ffd23f" />
              </Pie>
            </PieChart>
          </ResponsiveContainer>
          <div className="absolute inset-0 grid place-content-center text-center pointer-events-none">
            <span className="big">{activeAc}%</span>
            <small className="text-indigo-200 text-xs">academic share</small>
          </div>
        </div>

        <div>
          <h2 className="text-3xl mb-1">Your balance this week</h2>
          <p className="mut text-sm mb-2">
            Academic share rises before exams, career share rises before a registered drive.
          </p>
          <div className="mode">
            <button
              type="button"
              className={(overrideMode || (bal.mode === 'exam' ? 'exam' : 'normal')) === 'normal' ? 'on' : ''}
              onClick={() => {
                setOverrideMode('normal')
                toast('Normal week preview: 60% academic / 40% career')
              }}
            >
              Normal week
            </button>
            <button
              type="button"
              className={(overrideMode || (bal.mode === 'exam' ? 'exam' : 'normal')) === 'exam' ? 'on' : ''}
              onClick={() => {
                setOverrideMode('exam')
                toast('Exam week preview: 75% academic / 25% career')
              }}
            >
              Exam week
            </button>
          </div>
          <div className="flex flex-wrap gap-2 mt-2">
            <span className={`chip ${dash.risk_status === 'On track' ? 'ok' : dash.risk_status === 'At risk' ? 'warn' : 'bad'}`}>
              {dash.risk_status} ({dash.completion_pct}%)
            </span>
            {bal.clash_warning && <span className="chip warn">Clash week ahead</span>}
            <button type="button" className="btn s g" onClick={regen}>
              Auto-build weekly roadmap
            </button>
          </div>
        </div>
      </div>

      <div className="grid g2">
        <div className="card">
          <div className="flex justify-between items-center gap-2 mb-3">
            <h3 className="mb-0">Today&apos;s tasks</h3>
            <Link to="/day" className="btn s g">
              7-layer timeline
            </Link>
          </div>

          <form className="flex flex-wrap gap-2 mb-3" onSubmit={addTask}>
            <input
              type="text"
              className="flex-1 min-w-[160px]"
              placeholder="Add task, e.g. DBMS Module 3"
              value={newTask}
              onChange={(e) => setNewTask(e.target.value)}
            />
            <select className="w-auto" value={newKind} onChange={(e) => setNewKind(e.target.value)}>
              <option value="academic">Academic</option>
              <option value="career">Career</option>
            </select>
            <button className="btn s">Add</button>
          </form>

          {!dash.today_tasks.length && <p className="mut text-sm">No tasks yet. Click &quot;Auto-build weekly roadmap&quot; or add one above.</p>}
          {dash.today_tasks.map((t) => (
            <div key={t.id} className={`task ${t.kind === 'career' ? 'car' : ''} ${t.status}`}>
              <span className={`dot ${t.kind === 'career' ? 'c' : ''}`} />
              <div className="flex-1 min-w-[140px]">
                <div className="task-title font-semibold">
                  {t.pinned ? '📌 ' : ''}
                  {t.title}
                </div>
                <small className="mut">
                  {t.duration_minutes} min · {t.kind} · priority {t.priority_score}
                </small>
              </div>
              <div className="flex gap-1 flex-wrap">
                <button type="button" className="btn s" onClick={() => checkin(t, 'done')}>
                  Done
                </button>
                <button type="button" className="btn s g" onClick={() => checkin(t, 'partial')}>
                  Part
                </button>
                <button type="button" className="btn s g" onClick={() => checkin(t, 'missed')}>
                  Missed
                </button>
                <button type="button" className="btn s g" onClick={() => togglePin(t)} title="Pin task">
                  {t.pinned ? 'Unpin' : 'Pin'}
                </button>
              </div>
            </div>
          ))}
        </div>

        <div className="grid gap-6 content-start">
          <Stat
            t="Next exam"
            chip={dash.next_exam?.code || 'Study'}
            chipTone="bad"
            v={dash.next_exam ? `${dash.next_exam.days_left} days` : 'None set'}
            d={
              dash.next_exam
                ? `${dash.next_exam.name} · ${dash.next_exam.exam_date} · Priority ${dash.next_exam.priority}`
                : 'Set exam dates on the Study page.'
            }
          />
          <Stat
            t="Next drive"
            chip={dash.next_drive?.company || 'Career'}
            chipTone="car"
            v={dash.next_drive ? `${dash.next_drive.days_left} days` : 'Not listed'}
            d={
              dash.next_drive
                ? `${dash.next_drive.role} · ${dash.next_drive.drive_date}`
                : 'Upcoming college drives will appear here.'
            }
          />
        </div>
      </div>

      {fit && (
        <div className="card lift">
          <h3>Campus Fit</h3>
          <div className="grid g3 mb-2">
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

      <div className="card">
        <h3>This week</h3>
        <div className="wk">
          {dash.week_streak.map((d) => (
            <i key={d.date} className={`${d.active ? 'd' : ''} ${d.is_today ? 't' : ''}`} title={d.date}>
              {d.label}
            </i>
          ))}
        </div>
        <p className="mut text-sm mt-3">
          Highlighted yellow squares show days with completed study sessions. Dashed outline is today.
        </p>
      </div>
    </div>
  )
}
