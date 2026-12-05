import { TimetableUpload } from '../components/TimetableUpload'
import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Empty, Icon, Modal } from '../ui'
import { planChanged } from '../alarmSettings'
import { AlarmSettingsCard } from '../components/AlarmManager'
import { RoutineEditor } from '../components/RoutineEditor'
import { DayWheel, TipCard, blockColor, tipOf } from '../components/DayWheel'

// Local-date helpers (toISOString() would give the UTC date, which is yesterday early morning in IST)
const localISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const fromISO = (s) => new Date(`${s}T00:00:00`)
const addDays = (s, n) => {
  const d = fromISO(s)
  d.setDate(d.getDate() + n)
  return localISO(d)
}
const toMin = (t) => {
  const [h, m] = String(t || '0:0').split(':')
  return Number(h) * 60 + Number(m || 0)
}
const hhmmOf = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ''}` : `${m}m`)
const longDate = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
const shortDay = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
const relDay = (s, today) => (s === today ? 'Today' : s === addDays(today, 1) ? 'Tomorrow' : s === addDays(today, -1) ? 'Yesterday' : shortDay(s))
const ceil5 = (m) => Math.ceil(m / 5) * 5

const LAYER = {
  L0_free: { label: 'Free time', color: 'var(--ln)' },
  L1_sleep: { label: 'Sleep', color: '#c9d3f5', quiet: true },
  L2_latenight: { label: 'Late night', color: '#e6defa', quiet: true },
  L2_routine: { label: 'Routine', color: '#c9d3f5', quiet: true },
  L3_travel: { label: 'Travel', color: '#8a8fb8' },
  L4_classes: { label: 'Class', color: '#8a8fb8' },
  L5_calendar: { label: 'Calendar', color: 'var(--bad)' },
  L6_life: { label: 'Busy', color: 'var(--bad)' },
  L7_study_academic: { label: 'Study', color: 'var(--ac)' },
  L7_study_career: { label: 'Career', color: 'var(--ac2)' },
  L7_study_learning: { label: 'Self-learning', color: 'var(--ok)' },
  L7_buffer: { label: 'Buffer', color: 'var(--ln)' },
}

const TYPES = [
  ['busy', 'Busy'],
  ['holiday', 'Holiday (no classes)'],
  ['class_cancelled', 'Classes cancelled'],
  ['class_extended', 'Class extended'],
  ['extra_class', 'Extra class'],
  ['unwell', 'Unwell / low energy'],
]

const EXAMPLES = [
  'Busy tomorrow from 2 to 6',
  'Friday is a holiday',
  'Lab got extended till 5 pm today',
  'Not feeling well today',
  'I am done',
  'Need 30 more minutes',
]

const LANGS = [
  ['en-IN', 'English'],
  ['hi-IN', 'Hindi'],
  ['kn-IN', 'Kannada'],
  ['ta-IN', 'Tamil'],
  ['te-IN', 'Telugu'],
  ['ml-IN', 'Malayalam'],
]

const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null

export function DayPlanPage() {
  const { user, toast } = useApp()
  const today = localISO(new Date())
  const [dateStr, setDateStr] = useState(today)
  const [timeline, setTimeline] = useState(null)
  const [tomorrowTasks, setTomorrowTasks] = useState([]) // tomorrow's auto-placed tasks, offered when today has spare time
  const [routineData, setRoutineData] = useState(null)
  const [targets, setTargets] = useState([])
  const [slotForm, setSlotForm] = useState({ day_of_week: 0, start_time: '09:00', end_time: '10:00', label: '' })
  const [routineModal, setRoutineModal] = useState(false)
  const [targetForm, setTargetForm] = useState({ title: '', target_type: 'skill', mode: 'finish_in_days', value: 14, total_hours_needed: 18, hard_deadline: '' })

  // "Tell Lakshya" state
  const [say, setSay] = useState('')
  const [lang, setLang] = useState('en-IN')
  const [listening, setListening] = useState(false)
  const [changes, setChanges] = useState(null) // list of structured changes the AI understood
  const [commands, setCommands] = useState(null) // task commands: done / more time / move / skip
  const [source, setSource] = useState('')
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState('')
  const recRef = useRef(null)

  // Day wheel: selection and the last drag (so it can be undone)
  const [sel, setSel] = useState(null) // { kind: 'task', id } | { kind: 'free', start, end } | { kind: 'add' } | { kind: 'info', block }
  const [lastMove, setLastMove] = useState(null)
  const [rowTip, setRowTip] = useState(null) // hover card for the plan list

  const load = async () => {
    if (!user) return
    const [tl, rt, tg] = await Promise.all([
      api(`/api/student/planning/day/${dateStr}`),
      api('/api/student/planning/routine'),
      api('/api/student/planning/targets'),
    ])
    setTimeline(tl)
    // spare time today? then tomorrow's flexible tasks can be brought forward
    if (dateStr === today) {
      try {
        const tm = await api(`/api/student/planning/day/${addDays(today, 1)}`)
        const seen = new Map()
        tm.blocks.forEach((b) => {
          if (!b.task_id || b.task_status === 'done' || b.fixed) return
          const cur = seen.get(b.task_id) || { id: b.task_id, title: b.title.replace(/\(cont\.\)/, '').trim(), minutes: 0 }
          cur.minutes += b.duration_min
          seen.set(b.task_id, cur)
        })
        setTomorrowTasks([...seen.values()])
      } catch {
        setTomorrowTasks([])
      }
    } else setTomorrowTasks([])
    setRoutineData(rt)
    setTargets(tg)
    planChanged() // alarms re-read the plan
  }

  // keep the NOW marker and the plan fresh while the page is open
  useEffect(() => {
    if (!user || dateStr !== today) return undefined
    const t = setInterval(async () => {
      try {
        setTimeline(await api(`/api/student/planning/day/${dateStr}`))
      } catch {
        /* next tick */
      }
    }, 60000)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, dateStr])

  useEffect(() => {
    load().catch((ex) => toast(ex.message))
  }, [user, dateStr])

  useEffect(() => () => recRef.current?.stop?.(), [])

  /* ---------- Tell Lakshya ---------- */
  const startListening = () => {
    if (!SR) {
      toast('Voice input is not supported in this browser. Please type instead (Chrome or Edge work best).')
      return
    }
    if (listening) {
      recRef.current?.stop()
      return
    }
    const rec = new SR()
    rec.lang = lang
    rec.interimResults = true
    rec.continuous = false
    let finalText = ''
    rec.onresult = (ev) => {
      let interim = ''
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const t = ev.results[i][0].transcript
        if (ev.results[i].isFinal) finalText += `${t} `
        else interim += t
      }
      setSay((finalText + interim).trim())
    }
    rec.onerror = (ev) => {
      setListening(false)
      toast(ev.error === 'not-allowed' ? 'Microphone permission is blocked. Allow it in the browser, or type instead.' : 'Could not hear that. Try again or type.')
    }
    rec.onend = () => setListening(false)
    recRef.current = rec
    setListening(true)
    setSay('')
    rec.start()
  }

  const understand = async (text = say) => {
    if (text.trim().length < 3) return
    setBusy('interpret')
    setPreview(null)
    try {
      const res = await api('/api/student/planning/planner/interpret', { method: 'POST', body: { text } })
      setCommands(res.commands?.length ? res.commands : null)
      setChanges(res.changes?.length ? res.changes : null)
      setSource(res.source)
      if (!res.commands?.length && !res.changes?.length) {
        toast('I could not find anything to change. Try "I am busy tomorrow 2 to 6" or "I finished DBMS".')
      }
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const commandLabel = (c) =>
    ({
      done: `Mark done: ${c.task_title}`,
      extend: `Give ${c.minutes} more min: ${c.task_title}`,
      postpone: `Move to ${shortDay(c.to_date)}: ${c.task_title}`,
      skip: `Skip: ${c.task_title}`,
    })[c.action]

  const applyCommands = async () => {
    setBusy('cmd')
    try {
      const body = { commands: commands.map(({ action, task_id, minutes, to_date }) => ({ action, task_id, minutes, to_date })) }
      const res = await api('/api/student/planning/planner/commands/apply', { method: 'POST', body })
      toast(res.notes.join(' '))
      setCommands(null)
      if (!changes) setSay('')
      load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const editChange = (i, patch) => {
    setChanges(changes.map((c, idx) => (idx === i ? { ...c, ...patch } : c)))
    setPreview(null)
  }

  const addManual = () => {
    setChanges([...(changes || []), { type: 'busy', title: 'Busy', start_date: dateStr, end_date: dateStr, start_time: '09:00', end_time: '17:00', reason: '' }])
    setPreview(null)
  }

  const runPreview = async () => {
    setBusy('preview')
    try {
      setPreview(await api('/api/student/planning/planner/preview', { method: 'POST', body: { changes } }))
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const apply = async () => {
    setBusy('apply')
    try {
      const res = await api('/api/student/planning/planner/apply', { method: 'POST', body: { changes } })
      toast(res.why_changed)
      setChanges(null)
      setPreview(null)
      setSay('')
      if (res.first_date) setDateStr(res.first_date)
      else load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const undoLast = async () => {
    const res = await api('/api/student/planning/reschedule/undo', { method: 'POST' })
    toast(res.undone ? `Undone. Restored ${res.restored_tasks} task(s)${res.removed_changes ? ` and removed ${res.removed_changes} change(s)` : ''}.` : res.message)
    load()
  }

  /* ---------- Timeline actions ---------- */
  const checkin = async (taskId, status) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/checkin`, { method: 'PUT', body: { status } })
      if (res.note) toast(res.note)
      else if (status === 'done') toast('Marked done')
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const extendTask = async (taskId, minutes) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/extend`, { method: 'POST', body: { extra_minutes: minutes } })
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const postponeTask = async (taskId) => {
    try {
      await api(`/api/student/planning/tasks/${taskId}/move`, { method: 'POST', body: { to_date: addDays(dateStr, 1) } })
      toast('Moved to tomorrow')
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // Wheel: move / stretch / shrink a task. Everything after it is pushed later or pulled earlier around it.
  const moveTaskOnWheel = async (taskId, startMin, endMin) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/window`, { method: 'PUT', body: { start_time: hhmmOf(startMin), end_time: hhmmOf(endMin) } })
      setLastMove({ id: taskId, previous: res.previous })
      setSel({ kind: 'task', id: taskId })
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const addTaskOnWheel = async ({ title, kind, start, end }) => {
    try {
      const res = await api('/api/student/planning/tasks', { method: 'POST', body: { title, kind, scheduled_date: dateStr, start_time: hhmmOf(start), end_time: hhmmOf(end) } })
      setLastMove(null)
      setSel({ kind: 'task', id: res.id })
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const releaseTask = async (taskId, duration) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/unfix`, { method: 'PUT', body: duration ? { duration_minutes: duration } : {} })
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const undoWheelMove = async () => {
    if (!lastMove) return
    const { id, previous } = lastMove
    setLastMove(null)
    if (previous?.fixed && previous.start_time) await moveTaskOnWheel(id, toMin(previous.start_time), toMin(previous.end_time))
    else await releaseTask(id, previous?.duration_minutes)
  }

  // Bath, meals and sleep: longer or shorter for this one day
  const extendRoutine = async (title, minutes) => {
    try {
      const res = await api('/api/student/planning/routine-item/extend', { method: 'POST', body: { date_str: dateStr, title, extra_minutes: minutes } })
      toast(res.note)
      setSel(null)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // Free time: protect extra minutes after this free slice, so tasks that were there move later
  const extendFree = async (end, minutes) => {
    try {
      const res = await api('/api/student/planning/planner/apply', {
        method: 'POST',
        body: { changes: [{ type: 'busy', title: 'Free time', start_date: dateStr, end_date: dateStr, start_time: hhmmOf(end), end_time: hhmmOf(Math.min(1439, end + minutes)), reason: 'Extra free time' }] },
      })
      toast(res.why_changed || `Added ${minutes} min of free time.`)
      setSel(null)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const pullToToday = async (taskId, title) => {
    try {
      await api(`/api/student/planning/tasks/${taskId}/move`, { method: 'POST', body: { to_date: today } })
      toast(`${title} brought forward to today`)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const rollToToday = async (ids) => {
    try {
      for (const id of ids) await api(`/api/student/planning/tasks/${id}/move`, { method: 'POST', body: { to_date: today } })
      toast(`${ids.length} unfinished task(s) moved to today`)
      setDateStr(today)
    } catch (ex) {
      toast(ex.message)
      load()
    }
  }

  const postponeAllUnfit = async () => {
    try {
      for (const t of timeline.unplaced_tasks) await api(`/api/student/planning/tasks/${t.id}/move`, { method: 'POST', body: { to_date: addDays(dateStr, 1) } })
      toast('Moved to tomorrow')
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const addSlot = async (e) => {
    e.preventDefault()
    if (!slotForm.label.trim() || slotForm.end_time <= slotForm.start_time) {
      toast('Add a class name and make sure it ends after it starts.')
      return
    }
    try {
      await api('/api/student/planning/timetable/slots?keep_shared=true', {
        method: 'POST',
        body: { ...slotForm, day_of_week: Number(slotForm.day_of_week), label: slotForm.label.trim() },
      })
      setSlotForm({ ...slotForm, label: '' })
      toast('Class added. Your day is rebuilt around it.')
      load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const removeSlot = async (id) => {
    try {
      await api(`/api/student/planning/timetable/slots/${id}`, { method: 'DELETE' })
      load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  /* ---------- Settings ---------- */
  const addTarget = async (e) => {
    e.preventDefault()
    await api('/api/student/planning/targets', {
      method: 'POST',
      body: { ...targetForm, value: Number(targetForm.value), total_hours_needed: Number(targetForm.total_hours_needed), hard_deadline: targetForm.hard_deadline || null },
    })
    setTargetForm({ title: '', target_type: 'skill', mode: 'finish_in_days', value: 14, total_hours_needed: 18, hard_deadline: '' })
    toast('Added. Tap "Plan my week" on Home to schedule it.')
    load()
  }

  const removeTarget = async (id) => {
    await api(`/api/student/planning/targets/${id}`, { method: 'DELETE' })
    load()
  }

  const savePrefs = async (patch) => {
    await api('/api/student/planning/study-preferences', { method: 'PUT', body: { ...routineData.study_preferences, ...patch } })
    toast('Saved')
    load()
  }

  if (!user) return <Empty t="Daily plan" d="Sign in to see your day, tell Lakshya about changes, and get your timetable rescheduled." />
  if (!timeline) return <div className="card">Building your day...</div>

  const noClassReason = timeline.is_holiday
    ? `Holiday${timeline.day_marks.find((m) => m.event_type === 'holiday' || m.event_type === 'fest') ? `: ${timeline.day_marks.find((m) => m.event_type === 'holiday' || m.event_type === 'fest').title}` : ''}`
    : timeline.is_weekend
      ? 'Weekend'
      : !timeline.in_class_period
        ? timeline.class_period?.start && dateStr < timeline.class_period.start
          ? `Classes begin ${shortDay(timeline.class_period.start)}`
          : 'After the last working day'
        : null

  // ---- derived: task list, spare time, unfinished tasks on past days ----
  const taskMap = new Map()
  timeline.blocks.forEach((b) => {
    if (!b.task_id) return
    const cur = taskMap.get(b.task_id) || { id: b.task_id, title: b.title.replace(/\(cont\.\)/, '').trim(), start: b.start_min, startH: b.start_hhmm, end: b.end_min, endH: b.end_hhmm, minutes: 0, status: b.task_status, fixed: b.fixed, blk: b }
    cur.minutes += b.duration_min
    if (b.end_min > cur.end) { cur.end = b.end_min; cur.endH = b.end_hhmm }
    taskMap.set(b.task_id, cur)
  })
  const dayTasks = [...taskMap.values()].sort((a, b) => a.start - b.start)
  const otherBlocks = timeline.blocks.filter((b) => ['L3_travel', 'L4_classes', 'L5_calendar', 'L6_life'].includes(b.layer))
  const nowM = timeline.now_minutes
  const freeRuns = timeline.blocks
    .filter((b) => b.layer === 'L0_free' && (nowM == null || b.end_min > nowM))
    .map((b) => ({ start: nowM != null ? Math.max(b.start_min, ceil5(nowM)) : b.start_min, end: b.end_min }))
    .filter((r) => r.end - r.start >= 5)
  const maxFree = freeRuns.reduce((m, r) => Math.max(m, r.end - r.start), 0)
  const pullable = dateStr === today && !timeline.unplaced_tasks.length && maxFree >= 20 ? tomorrowTasks.filter((t) => t.minutes <= maxFree).slice(0, 2) : []
  const unfinishedPast = dateStr < today ? dayTasks.filter((t) => t.status !== 'done').map((t) => t.id) : []

  return (
    <div className="grid gap-4 pro">
      {/* Slim header: day + yesterday / today / tomorrow */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div>
          <h3 className="mb-0">{longDate(dateStr)}</h3>
          <small className="mut flex flex-wrap gap-x-3">
            {dateStr === today && <b>Today</b>}
            {noClassReason ? <span>{noClassReason}</span> : timeline.has_classes ? <span>Class day</span> : <span>No classes scheduled</span>}
            {timeline.day_marks
              .filter((m) => !['holiday', 'fest'].includes(m.event_type))
              .slice(0, 2)
              .map((m) => (
                <span key={m.title}>· {m.title}</span>
              ))}
          </small>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn s g" onClick={() => setDateStr(addDays(dateStr, -1))}>
            ← {relDay(addDays(dateStr, -1), today)}
          </button>
          {dateStr !== today && (
            <button type="button" className="btn s" onClick={() => setDateStr(today)}>
              Today
            </button>
          )}
          <button type="button" className="btn s g" onClick={() => setDateStr(addDays(dateStr, 1))}>
            {relDay(addDays(dateStr, 1), today)} →
          </button>
          <button type="button" className="btn s g" onClick={() => setRoutineModal(true)}>
            Settings
          </button>
        </div>
      </div>

      {!timeline.routine_saved && (
        <div className="card grid gap-2 notice">
          <b>Your daily routine is not set</b>
          <small className="mut">Add when you wake up, eat and sleep so Lakshya can time your study around them.</small>
          <div>
            <button type="button" className="btn s" onClick={() => setRoutineModal(true)}>
              Set my routine
            </button>
          </div>
        </div>
      )}

      {/* Wheel first, controls beside it */}
      <div className="grid lg:grid-cols-[minmax(0,560px)_minmax(0,1fr)] gap-5 items-start">
        <div className="card grid gap-2">
          <DayWheel timeline={timeline} selected={sel} onSelect={setSel} onMove={moveTaskOnWheel} nowMin={timeline.now_minutes} />
        </div>

        <div className="grid gap-4">
          {unfinishedPast.length > 0 && (
            <div className="card flex flex-wrap items-center justify-between gap-2 notice">
              <small>
                <b>{unfinishedPast.length} task(s) were not finished.</b> Bring them to today and Lakshya will find the time.
              </small>
              <button type="button" className="btn s" onClick={() => rollToToday(unfinishedPast)}>
                Move to today
              </button>
            </div>
          )}

          {timeline.overload_warning && <div className="alert text-sm font-semibold">This day is tight. Move something to tomorrow, or tell Lakshya what is going on.</div>}

          <WheelPanel
            timeline={timeline}
            tasks={dayTasks}
            sel={sel}
            setSel={setSel}
            dateStr={dateStr}
            today={today}
            onMove={moveTaskOnWheel}
            onAdd={addTaskOnWheel}
            onRelease={releaseTask}
            onDone={(id) => checkin(id, 'done')}
            onUndone={(id) => checkin(id, 'pending')}
            onExtendRoutine={extendRoutine}
            onExtendFree={extendFree}
            onExtend={extendTask}
            onTomorrow={postponeTask}
            onUndo={undoWheelMove}
            canUndo={!!lastMove}
          />

          {pullable.length > 0 && (
            <div className="card grid gap-2" style={{ borderLeft: '6px solid var(--ok)' }}>
              <small>
                <b>You have {fmtMin(maxFree)} free.</b> Want to get ahead?
              </small>
              {pullable.map((t) => (
                <div key={t.id} className="flex items-center justify-between gap-2">
                  <small className="truncate">
                    {t.title} · {fmtMin(t.minutes)}
                  </small>
                  <button type="button" className="btn s g shrink-0" onClick={() => pullToToday(t.id, t.title)}>
                    Do it today
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Plan list */}
          <div className="card grid gap-2">
            <div className="flex items-center justify-between gap-2">
              <b className="text-sm">{dateStr === today ? "Today's plan" : `Plan for ${relDay(dateStr, today)}`}</b>
              <button type="button" className="btn s g" onClick={() => setSel({ kind: 'add' })}>
                ＋ Add
              </button>
            </div>
            {!dayTasks.length && !otherBlocks.length && !timeline.unplaced_tasks.length && <small className="mut">Nothing scheduled yet.</small>}
            {[...dayTasks.map((t) => ({ ...t, isTask: true })), ...otherBlocks.map((b) => ({ id: `b${b.start_min}`, title: b.title, start: b.start_min, startH: b.start_hhmm, endH: b.end_hhmm, minutes: b.duration_min, blk: b, isTask: false }))]
              .sort((a, b) => a.start - b.start)
              .map((t) => {
                const done = t.status === 'done'
                const active = t.isTask && sel?.kind === 'task' && sel.id === t.id
                const live = nowM != null && nowM >= t.start && nowM < (t.end ?? t.start + t.minutes)
                return (
                  <div
                    key={t.id}
                    className="flex items-center gap-2 rounded-xl border-2 px-2.5 py-2 cursor-pointer"
                    style={{ borderColor: active ? 'var(--bd)' : 'var(--ln)', borderLeft: `7px solid ${t.isTask ? blockColor(t.blk) : (LAYER[t.blk.layer]?.color || 'var(--ln)')}`, background: 'var(--pa)', opacity: done ? 0.55 : 1 }}
                    onClick={() => setSel(t.isTask ? { kind: 'task', id: t.id } : { kind: 'info', block: t.blk })}
                    onMouseEnter={(ev) => setRowTip({ x: ev.clientX, y: ev.clientY, data: { ...tipOf(t.blk), title: t.title, time: `${t.startH} – ${t.endH}`, dur: fmtMin(t.minutes), tag: done ? 'Done' : tipOf(t.blk).tag } })}
                    onMouseMove={(ev) => setRowTip((r) => (r ? { ...r, x: ev.clientX, y: ev.clientY } : r))}
                    onMouseLeave={() => setRowTip(null)}
                  >
                    {t.isTask ? (
                      <button
                        type="button"
                        aria-label={done ? 'Mark not done' : 'Mark done'}
                        className="shrink-0 grid place-items-center rounded-full border-2 border-[var(--bd)]"
                        style={{ width: 22, height: 22, background: done ? 'var(--ok)' : 'transparent', color: '#fff', fontSize: 12, fontWeight: 900 }}
                        onClick={(e) => {
                          e.stopPropagation()
                          checkin(t.id, done ? 'pending' : 'done')
                        }}
                      >
                        {done ? '✓' : ''}
                      </button>
                    ) : (
                      <span className="shrink-0" style={{ width: 22 }} />
                    )}
                    <div className="min-w-0 flex-1">
                      <b className={`text-sm block truncate ${done ? 'line-through' : ''}`}>{t.title}</b>
                      <small className="mut">
                        {t.startH} – {t.endH} · {fmtMin(t.minutes)}
                        {live ? ' · now' : ''}
                      </small>
                    </div>
                  </div>
                )
              })}
            {timeline.unplaced_tasks.length > 0 && (
              <div className="p-2.5 rounded-xl border-2 border-dashed border-[var(--bad)] text-sm grid gap-1.5">
                <b>{timeline.unplaced_tasks.length} did not fit {dateStr === today ? 'today' : 'this day'}</b>
                {timeline.unplaced_tasks.map((t) => (
                  <div key={`${t.id}-${t.duration_minutes}`} className="flex items-center justify-between gap-2">
                    <small className="mut truncate">
                      {t.title} · {fmtMin(t.duration_minutes)}
                    </small>
                    <button type="button" className="btn s g shrink-0" onClick={() => postponeTask(t.id)}>
                      Tomorrow
                    </button>
                  </div>
                ))}
                {timeline.unplaced_tasks.length > 1 && (
                  <button type="button" className="btn s justify-self-start" onClick={postponeAllUnfit}>
                    Move all to tomorrow
                  </button>
                )}
              </div>
            )}
          </div>

          <details className="card">
            <summary className="font-bold cursor-pointer text-sm">Tell Lakshya what changed</summary>
            <div className="grid gap-3 mt-3">
          <div className="grid gap-3">
            <small className="mut">Busy, holiday, class extended, unwell... type it or say it, with timings. Lakshya will reschedule around it.</small>

            <div className="grid gap-2">
              <textarea rows={3} value={say} onChange={(e) => setSay(e.target.value)} placeholder='e.g. "I am busy tomorrow 2 to 6, and DBMS class got extended till 5 pm today"' />
              <div className="flex flex-wrap gap-2 items-center">
                <button
                  type="button"
                  className={`btn s ${listening ? '' : 'g'}`}
                  onClick={startListening}
                  title={SR ? 'Speak' : 'Voice is not supported in this browser'}
                >
                  {listening ? '● Listening... tap to stop' : <><Icon name="mic" /> Speak</>}
                </button>
                <select className="w-auto text-sm" value={lang} onChange={(e) => setLang(e.target.value)} disabled={listening} aria-label="Speaking language">
                  {LANGS.map(([code, name]) => (
                    <option key={code} value={code}>
                      {name}
                    </option>
                  ))}
                </select>
                <button type="button" className="btn s ml-auto" disabled={busy === 'interpret' || say.trim().length < 3} onClick={() => understand()}>
                  {busy === 'interpret' ? 'Understanding...' : 'Understand'}
                </button>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {EXAMPLES.map((ex) => (
                  <button key={ex} type="button" className="clean-chip cursor-pointer" onClick={() => setSay(ex)}>
                    {ex}
                  </button>
                ))}
              </div>
            </div>

            {commands && (
              <div className="grid gap-2 pt-3 border-t border-dashed border-[var(--ln)]">
                <b className="text-sm">Tasks I will update</b>
                {commands.map((c, i) => (
                  <div key={`${c.task_id}-${c.action}`} className="flex items-center justify-between gap-2 rounded-xl border-2 border-[var(--ln)] p-2.5 bg-[var(--bg)] text-sm">
                    <span>{commandLabel(c)}</span>
                    <button type="button" className="btn s g" aria-label="Remove" onClick={() => setCommands(commands.length > 1 ? commands.filter((_, k) => k !== i) : null)}>
                      <Icon name="x" size={14} />
                    </button>
                  </div>
                ))}
                <button type="button" className="btn s" disabled={busy === 'cmd'} onClick={applyCommands}>
                  {busy === 'cmd' ? 'Updating...' : 'Do this'}
                </button>
              </div>
            )}

            {changes && (
              <div className="grid gap-3 pt-3 border-t border-dashed border-[var(--ln)]">
                <div className="flex items-center justify-between">
                  <b className="text-sm">Here is what I understood</b>
                  <small className="mut">{source === 'ai' ? 'AI-read' : 'Quick-read'} · edit if needed</small>
                </div>

                {changes.map((c, i) => (
                  <div key={i} className="grid gap-2 rounded-xl border-2 border-[var(--ln)] p-3 bg-[var(--bg)]">
                    <div className="grid grid-cols-[1fr_auto] gap-2">
                      <select value={c.type} onChange={(e) => editChange(i, { type: e.target.value })}>
                        {TYPES.map(([v, l]) => (
                          <option key={v} value={v}>
                            {l}
                          </option>
                        ))}
                      </select>
                      <button type="button" className="btn s g" onClick={() => { setChanges(changes.filter((_, k) => k !== i)); setPreview(null) }} aria-label="Remove">
                        <Icon name="x" size={14} />
                      </button>
                    </div>
                    <input type="text" value={c.title} onChange={(e) => editChange(i, { title: e.target.value })} />
                    <div className="grid grid-cols-2 gap-2">
                      <label className="text-xs font-semibold">
                        From
                        <input type="date" value={c.start_date} onChange={(e) => editChange(i, { start_date: e.target.value, end_date: e.target.value > c.end_date ? e.target.value : c.end_date })} />
                      </label>
                      <label className="text-xs font-semibold">
                        To
                        <input type="date" min={c.start_date} value={c.end_date} onChange={(e) => editChange(i, { end_date: e.target.value })} />
                      </label>
                    </div>
                    {c.type !== 'holiday' && (
                      <div className="grid grid-cols-2 gap-2">
                        <label className="text-xs font-semibold">
                          {c.type === 'class_extended' ? 'Normally ends' : 'Start'}
                          <input type="time" value={c.start_time || ''} onChange={(e) => editChange(i, { start_time: e.target.value || null })} />
                        </label>
                        <label className="text-xs font-semibold">
                          {c.type === 'class_extended' ? 'Now ends' : 'End'}
                          <input type="time" value={c.end_time || ''} onChange={(e) => editChange(i, { end_time: e.target.value || null })} />
                        </label>
                      </div>
                    )}
                  </div>
                ))}

                <div className="flex flex-wrap gap-2">
                  <button type="button" className="btn s g" onClick={addManual}>
                    + Add another
                  </button>
                  <button type="button" className="btn s ml-auto" disabled={!changes.length || busy === 'preview'} onClick={runPreview}>
                    {busy === 'preview' ? 'Checking...' : 'See what changes'}
                  </button>
                </div>

                {preview && (
                  <div className="grid gap-3 rounded-xl border-2 border-[var(--bd)] p-3 bg-[var(--pa)]">
                    <b className="text-sm">{preview.why_changed}</b>

                    {preview.day_impacts.length > 0 && (
                      <div className="grid gap-1">
                        <small className="font-bold uppercase tracking-wide mut">Free time</small>
                        {preview.day_impacts.map((d) => (
                          <div key={d.date} className="flex justify-between text-sm gap-2">
                            <span>{shortDay(d.date)}</span>
                            <span>
                              {fmtMin(d.free_before)} → <b>{fmtMin(d.free_after)}</b>
                              {d.classes_before && !d.classes_after ? ' · no classes' : ''}
                            </span>
                          </div>
                        ))}
                      </div>
                    )}

                    {preview.moved_tasks.filter((m) => m.moved).length > 0 && (
                      <div className="grid gap-1">
                        <small className="font-bold uppercase tracking-wide mut">Study tasks moved</small>
                        {preview.moved_tasks
                          .filter((m) => m.moved)
                          .slice(0, 8)
                          .map((m, i) => (
                            <div key={i} className="flex justify-between text-sm gap-2">
                              <span className="truncate">{m.title}</span>
                              <span className="shrink-0 mut">
                                {shortDay(m.from_date)} → <b>{shortDay(m.to_date)}</b> {m.start_time}
                              </span>
                            </div>
                          ))}
                      </div>
                    )}

                    {preview.unfit_tasks.length > 0 && (
                      <div className="text-sm" style={{ color: 'var(--bad)' }}>
                        {preview.unfit_tasks.length} task(s) cannot fit before their deadline: {preview.unfit_tasks.map((t) => t.title).join(', ')}
                      </div>
                    )}

                    {!preview.day_impacts.length && !preview.moved_tasks.some((m) => m.moved) && (
                      <small className="mut">Nothing in your plan is affected.</small>
                    )}

                    <div className="flex gap-2 justify-end">
                      <button type="button" className="btn s g" onClick={() => setPreview(null)}>
                        Back
                      </button>
                      <button type="button" className="btn s" disabled={busy === 'apply'} onClick={apply}>
                        {busy === 'apply' ? 'Applying...' : 'Apply and reschedule'}
                      </button>
                    </div>
                  </div>
                )}
              </div>
            )}

            <button type="button" className="text-xs font-bold underline justify-self-start" onClick={undoLast}>
              Undo last change
            </button>
          </div>


            </div>
          </details>

          <details className="card">
            <summary className="font-bold cursor-pointer text-sm">My courses ({targets.length})</summary>
            <div className="grid gap-3 mt-3">
          <div className="grid gap-3">
            <small className="mut">Add a course or skill and its hours. Lakshya picks the timings and fits them into your free time.</small>
            {!targets.length && <p className="mut text-sm mb-0">Nothing yet. Add a course from Opportunities, or a skill below.</p>}
            {targets.map((tg) => (
              <div key={tg.id} className="clean-row">
                <div className="flex-1 min-w-[120px]">
                  <b className="text-sm block">{tg.title}</b>
                  <small className="mut">{tg.feasibility.summary}</small>
                </div>
                <span className={`clean-chip ${tg.feasibility.status === 'Feasible' ? 'ok' : tg.feasibility.status === 'Tight' ? 'warn' : 'bad'}`}>{tg.feasibility.status}</span>
                <button type="button" className="btn s g" onClick={() => removeTarget(tg.id)} aria-label={`Remove ${tg.title}`}>
                  <Icon name="x" size={14} />
                </button>
              </div>
            ))}
            <form className="grid gap-2 pt-3 border-t border-dashed border-[var(--ln)]" onSubmit={addTarget}>
              <input type="text" required placeholder="Skill or course (e.g. Power BI)" value={targetForm.title} onChange={(e) => setTargetForm({ ...targetForm, title: e.target.value })} />
              <div className="grid grid-cols-2 gap-2">
                <label className="text-xs font-semibold">
                  Hours needed
                  <input type="number" min="1" required value={targetForm.total_hours_needed} onChange={(e) => setTargetForm({ ...targetForm, total_hours_needed: e.target.value })} />
                </label>
                <label className="text-xs font-semibold">
                  Finish in (days)
                  <input type="number" min="1" required value={targetForm.value} onChange={(e) => setTargetForm({ ...targetForm, value: e.target.value })} />
                </label>
              </div>
              <button className="btn s">Add to my timetable</button>
            </form>
          </div>

            </div>
          </details>
        </div>
      </div>

      {rowTip && <TipCard tip={rowTip.data} x={rowTip.x} y={rowTip.y} />}

      <Modal open={routineModal} onClose={() => setRoutineModal(false)} title="Routine, study limits and class timetable">
        {routineData && (
          <div className="grid gap-4">
            <div>
              <b className="text-sm block mb-1">My daily routine</b>
              <RoutineEditor profiles={routineData.profiles} toast={toast} onSaved={load} />
            </div>
            <hr className="border-[var(--ln)]" />
            <AlarmSettingsCard />
            <hr className="border-[var(--ln)]" />
            <div className="grid sm:grid-cols-2 gap-3 text-sm">
              <label className="font-semibold">
                Max study hours per day
                <input type="number" step="0.5" value={routineData.study_preferences.max_study_hours_per_day} onChange={(e) => savePrefs({ max_study_hours_per_day: Number(e.target.value) })} />
              </label>
              <label className="font-semibold">
                Buffer reserved (min)
                <input type="number" value={routineData.study_preferences.buffer_minutes} onChange={(e) => savePrefs({ buffer_minutes: Number(e.target.value) })} />
              </label>
            </div>
            <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
              <input type="checkbox" className="w-auto" checked={routineData.study_preferences.minimum_plan_mode} onChange={(e) => savePrefs({ minimum_plan_mode: e.target.checked })} />
              Minimum plan mode (at most 2 hours of study a day)
            </label>
            <div>
              <b className="text-sm block mb-1">Upload weekly class timetable (photo, PDF, Word, Excel or CSV)</b>
              <TimetableUpload onSaved={load} label="Upload / scan timetable" />
            </div>
            <div>
              <b className="text-sm block mb-1">Weekly classes ({routineData.timetable_slots.length})</b>
              <form className="grid grid-cols-[auto_auto_auto_1fr_auto] items-center gap-2 mb-2 text-xs" onSubmit={addSlot}>
                <select value={slotForm.day_of_week} onChange={(e) => setSlotForm({ ...slotForm, day_of_week: e.target.value })} style={{ width: 'auto' }}>
                  {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d, i) => (
                    <option key={d} value={i}>
                      {d}
                    </option>
                  ))}
                </select>
                <input type="time" value={slotForm.start_time} onChange={(e) => setSlotForm({ ...slotForm, start_time: e.target.value })} style={{ width: 104 }} />
                <input type="time" value={slotForm.end_time} onChange={(e) => setSlotForm({ ...slotForm, end_time: e.target.value })} style={{ width: 104 }} />
                <input type="text" placeholder="Class (e.g. DBMS)" value={slotForm.label} onChange={(e) => setSlotForm({ ...slotForm, label: e.target.value })} />
                <button className="btn s">Add</button>
              </form>
              <div className="grid gap-1 max-h-40 overflow-auto text-xs">
                {routineData.timetable_slots.map((s) => (
                  <div key={s.id} className="p-1.5 border border-[var(--ln)] rounded flex items-center justify-between gap-2">
                    <span>
                      {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][s.day_of_week]} · {s.start_time}-{s.end_time} · {s.label}
                    </span>
                    <button type="button" className="btn s g" onClick={() => removeSlot(s.id)} aria-label={`Remove ${s.label}`}>
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>

    </div>
  )
}

/* ---------- Controls under the day wheel: edit the selected task's time, add a task, release to auto ---------- */
const KIND_OPTIONS = [
  ['academic', 'Study'],
  ['career', 'Career'],
  ['learning', 'Self-learning'],
]

function WheelPanel({ timeline, tasks, sel, setSel, dateStr, today, onMove, onAdd, onRelease, onDone, onUndone, onExtend, onExtendRoutine, onExtendFree, onTomorrow, onUndo, canUndo }) {
  const nowM = timeline.now_minutes
  const pending = tasks.filter((t) => t.status !== 'done')
  // with nothing selected, focus on what is happening now or what comes next
  const auto = dateStr < today ? null : nowM != null ? pending.find((t) => nowM >= t.start && nowM < t.end) || pending.find((t) => t.start >= nowM) || null : pending[0] || null
  const autoTag = auto && nowM != null && nowM >= auto.start && nowM < auto.end ? 'Happening now' : 'Up next'
  const focusId = sel?.kind === 'task' ? sel.id : !sel && auto ? auto.id : null
  const task = focusId ? tasks.find((t) => t.id === focusId) : null
  const block = focusId ? timeline.blocks.find((b) => b.task_id === focusId) : null

  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState('academic')

  const defaultStart = () => {
    if (dateStr === today && nowM != null) return Math.min(1380, Math.ceil((nowM + 5) / 15) * 15)
    return 9 * 60
  }

  useEffect(() => {
    if (block) {
      setFrom(block.start_hhmm)
      setTo(block.end_hhmm)
    } else if (sel?.kind === 'free') {
      setFrom(hhmmOf(sel.start))
      setTo(hhmmOf(Math.min(sel.end, sel.start + 90)))
      setTitle('')
    } else if (sel?.kind === 'add') {
      const s0 = defaultStart()
      setFrom(hhmmOf(s0))
      setTo(hhmmOf(Math.min(1440, s0 + 60)))
      setTitle('')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sel?.kind, sel?.id, sel?.start, focusId, block?.start_min, block?.end_min])

  // first free stretch after this task that is long enough for all of it
  const laterSlot = (() => {
    if (!task) return null
    for (const b of timeline.blocks) {
      if (b.layer !== 'L0_free' || b.end_min <= task.end) continue
      if (nowM != null && b.end_min <= nowM) continue
      const s = ceil5(Math.max(b.start_min, task.end, nowM ?? 0))
      if (b.end_min - s >= task.minutes) return { s, e: s + task.minutes }
    }
    return null
  })()

  const timeRow = (
    <div className="grid grid-cols-2 gap-2">
      <label className="text-xs font-semibold">
        From
        <input type="time" value={from} onChange={(e) => setFrom(e.target.value)} />
      </label>
      <label className="text-xs font-semibold">
        To
        <input type="time" value={to} onChange={(e) => setTo(e.target.value)} />
      </label>
    </div>
  )

  const addForm = (
    <div className="grid gap-2">
      <div className="grid sm:grid-cols-[1fr_auto] gap-2">
        <input type="text" placeholder="What will you do? (e.g. DBMS revision)" value={title} onChange={(e) => setTitle(e.target.value)} />
        <select value={kind} onChange={(e) => setKind(e.target.value)} style={{ width: 'auto' }}>
          {KIND_OPTIONS.map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
      </div>
      {timeRow}
      <button type="button" className="btn" disabled={!title.trim() || !from || !to || toMin(to) <= toMin(from)} onClick={() => onAdd({ title: title.trim(), kind, start: toMin(from), end: toMin(to) })}>
        Add, {from || '--:--'} to {to || '--:--'}
      </button>
      <small className="mut">Other tasks move around it: later if they were in the way, earlier if there is room.</small>
    </div>
  )

  let body
  let accent = 'var(--ln)'

  if (task && block) {
    accent = blockColor(block)
    const done = task.status === 'done'
    const tag = sel?.kind === 'task' ? 'Selected' : autoTag
    body = (
      <div className="grid gap-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <small className="font-bold uppercase tracking-wide mut">{done ? 'Done' : tag}</small>
            <b className="block text-base">{task.title}</b>
            <small className="mut">
              {block.start_hhmm} – {task.endH} · {fmtMin(task.minutes)}
              {task.fixed ? ' · set by you' : ' · timed by Lakshya'}
            </small>
          </div>
          {canUndo && (
            <button type="button" className="btn s g" onClick={onUndo}>
              ↶ Undo move
            </button>
          )}
        </div>

        {done ? (
          <div>
            <button type="button" className="btn s g" onClick={() => onUndone(task.id)}>
              Not actually done? Undo
            </button>
          </div>
        ) : (
          <>
            <button type="button" className="btn" onClick={() => onDone(task.id)}>
              ✓ Done{nowM != null && dateStr === today && nowM < task.end ? ' (next task starts now)' : ''}
            </button>

            <div className="grid gap-1.5">
              <small className="font-bold mut">Need a different amount of time?</small>
              <div className="flex flex-wrap gap-1.5">
                <button type="button" className="btn s g" disabled={task.minutes <= 15} onClick={() => onMove(task.id, block.start_min, block.start_min + task.minutes - 15)}>
                  − 15 min
                </button>
                {[15, 30, 60].map((m) => (
                  <button key={m} type="button" className="btn s g" onClick={() => onExtend(task.id, m)}>
                    + {m === 60 ? '1 hour' : `${m} min`}
                  </button>
                ))}
              </div>
            </div>

            <div className="grid gap-1.5">
              <small className="font-bold mut">Cannot make this time?</small>
              <div className="flex flex-wrap gap-1.5">
                {laterSlot ? (
                  <button type="button" className="btn s g" onClick={() => onMove(task.id, laterSlot.s, laterSlot.e)}>
                    Later today, {hhmmOf(laterSlot.s)}
                  </button>
                ) : (
                  <button type="button" className="btn s g" disabled>
                    No room later today
                  </button>
                )}
                <button type="button" className="btn s g" onClick={() => onTomorrow(task.id)}>
                  Postpone to tomorrow
                </button>
              </div>
            </div>

            <details>
              <summary className="text-xs font-bold cursor-pointer">Set exact time</summary>
              <div className="grid gap-2 mt-2">
                {timeRow}
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" className="btn s" disabled={!from || !to || toMin(to) <= toMin(from)} onClick={() => onMove(task.id, toMin(from), toMin(to))}>
                    Set this time
                  </button>
                  {task.fixed && (
                    <button type="button" className="btn s g" onClick={() => onRelease(task.id)}>
                      Let Lakshya time it
                    </button>
                  )}
                </div>
                <small className="mut">You can also drag the task on the wheel, or pull either white dot to stretch it. Everything else shifts around it.</small>
              </div>
            </details>
          </>
        )}
      </div>
    )
  } else if (sel?.kind === 'free') {
    accent = '#14b8c9'
    body = (
      <div className="grid gap-2">
        <b>
          Free {hhmmOf(sel.start)} – {hhmmOf(sel.end)} ({fmtMin(sel.end - sel.start)})
        </b>
        <div className="grid gap-1.5">
          <small className="font-bold mut">Want more free time here?</small>
          <div className="flex flex-wrap gap-1.5">
            {[15, 30, 60].map((m) => (
              <button key={m} type="button" className="btn s g" onClick={() => onExtendFree(sel.end, m)}>
                + {m === 60 ? '1 hour' : `${m} min`} free
              </button>
            ))}
          </div>
          <small className="mut">Tasks after it move later.</small>
        </div>
        <small className="font-bold mut">Or add a task here</small>
        {addForm}
      </div>
    )
  } else if (sel?.kind === 'add') {
    accent = '#ff3d8b'
    body = (
      <div className="grid gap-2">
        <b>Add a task at a time you choose</b>
        {addForm}
      </div>
    )
  } else if (sel?.kind === 'info') {
    accent = blockColor(sel.block)
    const t = sel.block.title
    const routineTitle = ['Bath & get ready', 'Breakfast', 'Lunch', 'Evening snacks', 'Dinner'].includes(t)
    const sleepMorning = t.startsWith('Sleep (morning)')
    const sleepNight = t.startsWith('Sleep (night)')
    const canStretch = routineTitle || sleepMorning || sleepNight
    const stretchLabel = sleepMorning ? 'Sleep in (wake up later)' : sleepNight ? 'Go to bed earlier' : 'Need more time today?'
    body = (
      <div className="grid gap-2">
        <div>
          <b className="block">{t}</b>
          <small className="mut">
            {sel.block.start_hhmm} – {sel.block.end_hhmm} · {fmtMin(sel.block.duration_min)}
          </small>
        </div>
        {canStretch ? (
          <div className="grid gap-1.5">
            <small className="font-bold mut">{stretchLabel}</small>
            <div className="flex flex-wrap gap-1.5">
              {!(sleepMorning || sleepNight) && (
                <button type="button" className="btn s g" disabled={sel.block.duration_min <= 10} onClick={() => onExtendRoutine(t, -5)}>
                  − 5 min
                </button>
              )}
              {[15, 30, 60].map((m) => (
                <button key={m} type="button" className="btn s g" onClick={() => onExtendRoutine(t, m)}>
                  + {m === 60 ? '1 hour' : `${m} min`}
                </button>
              ))}
            </div>
            <small className="mut">This day only. Your study tasks move around it.</small>
          </div>
        ) : (
          <small className="mut">Study tasks flow around this. If it changed today, tell Lakshya below.</small>
        )}
      </div>
    )
  } else {
    body = (
      <div className="flex flex-wrap items-center justify-between gap-2">
        <small className="mut">{dateStr < today ? 'Tap a task on the wheel to see it.' : 'Nothing left to do. Tap a free slice on the wheel to add something.'}</small>
        <button type="button" className="btn s" onClick={() => setSel({ kind: 'add' })}>
          ＋ Add task
        </button>
      </div>
    )
  }

  return (
    <div className="card" style={{ borderLeft: `8px solid ${accent}` }}>
      {body}
      {sel && (
        <div className="mt-2 flex gap-2 justify-end">
          <button type="button" className="btn s g" onClick={() => setSel(null)}>
            Close
          </button>
        </div>
      )}
    </div>
  )
}
