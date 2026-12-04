import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, Empty, Modal } from '../ui'
import { planChanged } from '../alarmSettings'
import { AlarmSettingsCard } from '../components/AlarmManager'
import { RoutineEditor } from '../components/RoutineEditor'

// Local-date helpers (toISOString() would give the UTC date, which is yesterday early morning in IST)
const localISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const fromISO = (s) => new Date(`${s}T00:00:00`)
const addDays = (s, n) => {
  const d = fromISO(s)
  d.setDate(d.getDate() + n)
  return localISO(d)
}
const mondayOf = (s) => {
  const d = fromISO(s)
  d.setDate(d.getDate() - ((d.getDay() + 6) % 7))
  return localISO(d)
}
const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ''}` : `${m}m`)
const longDate = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
const shortDay = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })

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
  const [overview, setOverview] = useState(null)
  const [routineData, setRoutineData] = useState(null)
  const [targets, setTargets] = useState([])
  const [showRoutine, setShowRoutine] = useState(true) // full 0-24h view by default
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

  const weekStart = mondayOf(dateStr)

  const load = async () => {
    if (!user) return
    const [tl, ov, rt, tg] = await Promise.all([
      api(`/api/student/planning/day/${dateStr}`),
      api(`/api/student/planning/overview?start=${weekStart}&days=7`),
      api('/api/student/planning/routine'),
      api('/api/student/planning/targets'),
    ])
    setTimeline(tl)
    setOverview(ov)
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

  const keepDefaultRoutine = async () => {
    try {
      for (const k of ['college_day', 'weekend', 'holiday']) {
        const { saved, ...rest } = routineData.profiles[k]
        await api('/api/student/planning/routine', { method: 'PUT', body: { ...rest, profile_kind: k } })
      }
      toast('Using the default routine. You can change it any time.')
      load()
    } catch (ex) {
      toast(ex.message)
    }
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

  const uploadTimetable = async (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    const fd = new FormData()
    fd.append('file', f)
    const res = await api('/api/student/planning/timetable/upload-csv', { method: 'POST', body: fd })
    toast(`Imported ${res.imported} weekly class slots`)
    load()
  }

  if (!user) return <Empty t="Daily plan" d="Sign in to see your day, tell Lakshya about changes, and get your timetable rescheduled." />
  if (!timeline || !overview) return <div className="card">Building your day...</div>

  const blocks = timeline.blocks.filter((b) => showRoutine || !LAYER[b.layer]?.quiet)
  const noClassReason = timeline.is_holiday
    ? `Holiday${timeline.day_marks.find((m) => m.event_type === 'holiday' || m.event_type === 'fest') ? `: ${timeline.day_marks.find((m) => m.event_type === 'holiday' || m.event_type === 'fest').title}` : ''}`
    : timeline.is_weekend
      ? 'Weekend'
      : !timeline.in_class_period
        ? timeline.class_period?.start && dateStr < timeline.class_period.start
          ? `Classes begin ${shortDay(timeline.class_period.start)}`
          : 'After the last working day'
        : null
  const studyPct = timeline.total_free_minutes ? Math.min(100, Math.round((timeline.used_study_minutes / timeline.total_free_minutes) * 100)) : 0

  return (
    <div className="grid gap-6">
      {/* 1. Date header + week strip */}
      <div className="card grid gap-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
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
            <button type="button" className="btn s g" onClick={() => setDateStr(addDays(dateStr, -1))} aria-label="Previous day">
              ←
            </button>
            <button type="button" className="btn s g" onClick={() => setDateStr(today)}>
              Today
            </button>
            <button type="button" className="btn s g" onClick={() => setDateStr(addDays(dateStr, 1))} aria-label="Next day">
              →
            </button>
            <input type="date" className="w-auto" value={dateStr} onChange={(e) => e.target.value && setDateStr(e.target.value)} />
            <button type="button" className="btn s g" onClick={() => setRoutineModal(true)}>
              Settings
            </button>
          </div>
        </div>

        <div className="grid grid-cols-7 gap-2">
          {overview.days.map((d) => {
            const sel = d.date === dateStr
            const tone = d.is_holiday ? 'var(--ok)' : d.marks.length ? 'var(--bad)' : 'transparent'
            return (
              <button
                key={d.date}
                type="button"
                onClick={() => setDateStr(d.date)}
                className={`rounded-xl border-2 p-2 text-center grid gap-0.5 transition ${sel ? 'bg-[var(--ac)] text-[var(--on)] border-[var(--bd)]' : 'bg-[var(--pa)] border-[var(--ln)] hover:border-[var(--bd)]'}`}
              >
                <span className="text-[11px] font-bold uppercase tracking-wide opacity-80">{fromISO(d.date).toLocaleDateString(undefined, { weekday: 'short' })}</span>
                <b className="text-lg leading-none">{fromISO(d.date).getDate()}</b>
                <span className="text-[11px] opacity-80">
                  {d.is_holiday ? 'Holiday' : !d.has_classes ? 'Free' : d.task_count ? `${d.tasks_done}/${d.task_count} done` : '—'}
                </span>
                <i className="mx-auto mt-0.5 block h-1.5 w-6 rounded-full" style={{ background: tone }} />
              </button>
            )
          })}
        </div>
      </div>

      {!routineData.profiles.college_day.saved && (
        <div className="card grid gap-2" style={{ border: '2px solid var(--ac)' }}>
          <b>Set up your day</b>
          <small className="mut">
            Tell Lakshya when you wake up, eat and sleep so the timetable fits your day. Until then it uses sensible defaults (wake 6:30, lunch 1:00, snacks 5:30, dinner 7:30, sleep 10:30).
          </small>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn s" onClick={() => setRoutineModal(true)}>
              Answer a few questions
            </button>
            <button type="button" className="btn s g" onClick={keepDefaultRoutine}>
              Keep defaults
            </button>
          </div>
        </div>
      )}

      {timeline.overload_warning && (
        <div className="alert text-sm font-semibold">
          Today is tight. Tell Lakshya what is going on below, or switch on Minimum plan in Settings.
        </div>
      )}

      <div className="grid lg:grid-cols-[1.5fr_1fr] gap-6 items-start">
        {/* 2. Timeline */}
        <div className="card grid gap-3">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <h3 className="mb-0">Your day</h3>
            <label className="flex items-center gap-2 text-xs font-semibold cursor-pointer">
              <input type="checkbox" className="w-auto" checked={showRoutine} onChange={(e) => setShowRoutine(e.target.checked)} />
              Show sleep and meals
            </label>
          </div>

          {!blocks.length && <p className="mut text-sm mb-0">Nothing scheduled yet.</p>}

          <div className="grid gap-2">
            {blocks.map((b, idx) => {
              const meta = LAYER[b.layer] || { label: '', color: 'var(--ln)' }
              const isNow = timeline.now_minutes != null && timeline.now_minutes >= b.start_min && timeline.now_minutes < b.end_min
              const isTask = !!b.task_id
              return (
                <div
                  key={idx}
                  className={`grid grid-cols-[64px_1fr_auto] items-center gap-3 rounded-xl border-2 p-3 ${isNow ? 'border-[var(--bad)]' : 'border-[var(--ln)]'} ${b.task_status === 'done' ? 'opacity-60' : ''}`}
                  style={{ borderLeft: `8px solid ${meta.color}`, background: 'var(--pa)' }}
                >
                  <div className="text-sm font-bold leading-tight">
                    {b.start_hhmm}
                    <small className="block mut font-normal">{fmtMin(b.duration_min)}</small>
                  </div>
                  <div className="min-w-0">
                    <b className={`text-sm block truncate ${b.task_status === 'done' ? 'line-through' : ''}`}>{b.title}</b>
                    <small className="mut">
                      {meta.label} · until {b.end_hhmm}
                      {isNow ? ' · now' : ''}
                    </small>
                  </div>
                  {isTask && b.task_status !== 'done' ? (
                    <div className="flex flex-wrap justify-end gap-1.5">
                      <button type="button" className="btn s" onClick={() => checkin(b.task_id, 'done')} title="Finished? The next task starts from now">
                        Done
                      </button>
                      <select
                        aria-label="Need more time"
                        value=""
                        style={{ width: 'auto', padding: '4px 6px' }}
                        onChange={(e) => e.target.value && extendTask(b.task_id, Number(e.target.value))}
                      >
                        <option value="">More time</option>
                        <option value="15">+15 min</option>
                        <option value="30">+30 min</option>
                        <option value="60">+1 hour</option>
                      </select>
                      <button type="button" className="btn s g" onClick={() => postponeTask(b.task_id)} title="Move to tomorrow">
                        Tomorrow
                      </button>
                    </div>
                  ) : isTask ? (
                    <div className="flex items-center gap-2">
                      <span className="clean-chip ok">Done</span>
                      <button type="button" className="btn s g" onClick={() => checkin(b.task_id, 'pending')} title="Not actually done? Put it back">
                        Undo
                      </button>
                    </div>
                  ) : null}
                </div>
              )
            })}
          </div>

          {timeline.unplaced_tasks.length > 0 && (
            <div className="p-3 rounded-xl border-2 border-dashed border-[var(--bad)] text-sm grid gap-1">
              <b>{timeline.unplaced_tasks.length} task(s) did not fit today</b>
              {timeline.unplaced_tasks.map((t) => (
                <div key={`${t.id}-${t.duration_minutes}`} className="flex items-center justify-between gap-2">
                  <small className="mut">
                    {t.title} · {fmtMin(t.duration_minutes)}
                  </small>
                  <button type="button" className="btn s g" onClick={() => postponeTask(t.id)}>
                    Move to tomorrow
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        {/* 3. Right column */}
        <div className="grid gap-6">
          <AlarmSettingsCard />

          {/* Tell Lakshya */}
          <div className="card grid gap-3">
            <div>
              <h3 className="mb-0">Tell Lakshya what changed</h3>
              <small className="mut">Busy, holiday, class extended, unwell... type it or say it, with timings. Lakshya will reschedule around it.</small>
            </div>

            <div className="grid gap-2">
              <textarea rows={3} value={say} onChange={(e) => setSay(e.target.value)} placeholder='e.g. "I am busy tomorrow 2 to 6, and DBMS class got extended till 5 pm today"' />
              <div className="flex flex-wrap gap-2 items-center">
                <button
                  type="button"
                  className={`btn s ${listening ? '' : 'g'}`}
                  onClick={startListening}
                  title={SR ? 'Speak' : 'Voice is not supported in this browser'}
                >
                  {listening ? '● Listening... tap to stop' : '🎤 Speak'}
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
                      ✕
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
                        ✕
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

          {/* Today at a glance */}
          <div className="card grid gap-2">
            <h3 className="mb-0">Today at a glance</h3>
            <div className="grid grid-cols-3 gap-2 text-center">
              <div>
                <div className="big text-2xl">{fmtMin(timeline.total_free_minutes)}</div>
                <small className="mut">free</small>
              </div>
              <div>
                <div className="big text-2xl">{fmtMin(timeline.used_study_minutes)}</div>
                <small className="mut">planned</small>
              </div>
              <div>
                <div className="big text-2xl">{fmtMin(timeline.reserved_buffer_minutes)}</div>
                <small className="mut">buffer</small>
              </div>
            </div>
            <Bar pct={studyPct} />
          </div>

          {/* Self-learning */}
          <div className="card grid gap-3">
            <div>
              <h3 className="mb-0">My self-learning</h3>
              <small className="mut">Courses and skills you are learning on your own are added to your timetable.</small>
            </div>
            {!targets.length && <p className="mut text-sm mb-0">Nothing yet. Add a course from Opportunities, or a skill below.</p>}
            {targets.map((tg) => (
              <div key={tg.id} className="clean-row">
                <div className="flex-1 min-w-[120px]">
                  <b className="text-sm block">{tg.title}</b>
                  <small className="mut">{tg.feasibility.summary}</small>
                </div>
                <span className={`clean-chip ${tg.feasibility.status === 'Feasible' ? 'ok' : tg.feasibility.status === 'Tight' ? 'warn' : 'bad'}`}>{tg.feasibility.status}</span>
                <button type="button" className="btn s g" onClick={() => removeTarget(tg.id)} aria-label={`Remove ${tg.title}`}>
                  ✕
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
      </div>

      <Modal open={routineModal} onClose={() => setRoutineModal(false)} title="Routine, study limits and class timetable">
        {routineData && (
          <div className="grid gap-4">
            <div>
              <b className="text-sm block mb-1">My daily routine</b>
              <RoutineEditor profiles={routineData.profiles} toast={toast} onSaved={load} />
            </div>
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
              <b className="text-sm block mb-1">Upload weekly class timetable (CSV: day, start_time, end_time, label)</b>
              <input type="file" accept=".csv" onChange={uploadTimetable} />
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
