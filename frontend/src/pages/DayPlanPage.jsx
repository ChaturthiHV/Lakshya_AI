import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Empty, Modal } from '../ui'

export function DayPlanPage() {
  const { user, toast } = useApp()
  const [dateStr, setDateStr] = useState(() => new Date().toISOString().slice(0, 10))
  const [timeline, setTimeline] = useState(null)
  const [routineData, setRoutineData] = useState(null)
  const [targets, setTargets] = useState([])
  const [lifeModal, setLifeModal] = useState(false)
  const [routineModal, setRoutineModal] = useState(false)
  const [lifeForm, setLifeForm] = useState({
    title: 'College Function',
    kind: 'function',
    start_date: new Date().toISOString().slice(0, 10),
    start_time: '10:00',
    end_time: '18:00',
  })
  const [quickSentence, setQuickSentence] = useState('')
  const [preview, setPreview] = useState(null)
  const [targetForm, setTargetForm] = useState({ title: '', target_type: 'skill', mode: 'finish_in_days', value: 14, total_hours_needed: 18, hard_deadline: '' })

  const load = async () => {
    if (!user) return
    const [tl, rt, tg] = await Promise.all([
      api(`/api/student/planning/day/${dateStr}`),
      api('/api/student/planning/routine'),
      api('/api/student/planning/targets'),
    ])
    setTimeline(tl)
    setRoutineData(rt)
    setTargets(tg)
  }

  useEffect(() => {
    load()
  }, [user, dateStr])

  const parseQuick = async () => {
    if (!quickSentence.trim()) return
    const res = await api('/api/student/planning/quick-add', {
      method: 'POST',
      body: { sentence: quickSentence },
    })
    setLifeForm({
      title: res.title,
      kind: res.kind,
      start_date: res.start_date,
      start_time: res.start_time,
      end_time: res.end_time,
    })
    toast('Parsed sentence! Review and preview reschedule.')
  }

  const runPreview = async () => {
    const res = await api('/api/student/planning/life-events/preview', { method: 'POST', body: lifeForm })
    setPreview(res)
  }

  const confirmLife = async () => {
    const res = await api('/api/student/planning/life-events/confirm', { method: 'POST', body: lifeForm })
    toast(res.why_changed)
    setPreview(null)
    setLifeModal(false)
    load()
  }

  const undoLast = async () => {
    const res = await api('/api/student/planning/reschedule/undo', { method: 'POST' })
    toast(res.undone ? `Restored ${res.restored_tasks} task(s)` : res.message)
    load()
  }

  const extendTask = async (taskId) => {
    const res = await api(`/api/student/planning/tasks/${taskId}/extend`, {
      method: 'POST',
      body: { extra_minutes: 30 },
    })
    toast(res.note)
    load()
  }

  const addTarget = async (e) => {
    e.preventDefault()
    await api('/api/student/planning/targets', {
      method: 'POST',
      body: { ...targetForm, value: Number(targetForm.value), total_hours_needed: Number(targetForm.total_hours_needed), hard_deadline: targetForm.hard_deadline || null },
    })
    setTargetForm({ title: '', target_type: 'skill', mode: 'finish_in_days', value: 14, total_hours_needed: 18, hard_deadline: '' })
    toast('Learning target added with feasibility check')
    load()
  }

  const savePrefs = async (patch) => {
    await api('/api/student/planning/study-preferences', {
      method: 'PUT',
      body: { ...routineData.study_preferences, ...patch },
    })
    toast('Study preferences updated')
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

  if (!user) return <Empty t="Daily plan" d="Sign in to view your 7-layer IST timetable, life-event rescheduler, and time budget feasibility." />
  if (!timeline) return <div className="card">Building your 7-layer IST timeline...</div>

  return (
    <div className="grid gap-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <label className="text-sm font-semibold">Date (IST):</label>
          <input type="date" className="w-auto" value={dateStr} onChange={(e) => setDateStr(e.target.value)} />
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn s" onClick={() => setLifeModal(true)}>
            Add life event
          </button>
          <button type="button" className="btn s g" onClick={undoLast}>
            Undo last reschedule
          </button>
          <button type="button" className="btn s g" onClick={() => setRoutineModal(true)}>
            Routine & timetable
          </button>
        </div>
      </div>

      {timeline.overload_warning && (
        <div className="alert text-sm font-semibold">
          Health guard warning: free time is tight today. Consider switching to Minimum Plan Mode.
        </div>
      )}

      <div className="grid lg:grid-cols-[2fr_1fr] gap-6 items-start">
        <div className="card">
          <h3>Day timeline (wake-up to sleep)</h3>
          <div className="tl2">
            {timeline.blocks.map((b, idx) => {
              const isNow = timeline.now_minutes != null && timeline.now_minutes >= b.start_min && timeline.now_minutes < b.end_min
              return (
                <div key={idx} className={`slot ${b.layer} ${isNow ? 'nowb' : ''}`}>
                  <time>{b.start_hhmm}</time>
                  <div>
                    <b>{b.title}</b>
                    <small className="mut block">
                      {b.start_hhmm} – {b.end_hhmm} ({b.duration_min} min)
                    </small>
                  </div>
                  <div className="flex gap-1 items-center">
                    {isNow && <span className="chip bad">Now</span>}
                    {b.task_id && (
                      <button type="button" className="btn s g" onClick={() => extendTask(b.task_id)}>
                        +30m
                      </button>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>

        <div className="grid gap-6">
          <div className="card">
            <h3>Health guard & budget</h3>
            <p className="text-sm mut">
              Free time today: <b>{timeline.total_free_minutes} min</b> · Planned study: <b>{timeline.used_study_minutes} min</b> · Buffer reserved: <b>{timeline.reserved_buffer_minutes} min</b>
            </p>
            <div className="flex flex-wrap gap-2 mt-3">
              <button
                type="button"
                className={`btn s ${routineData?.study_preferences.minimum_plan_mode ? '' : 'g'}`}
                onClick={() => savePrefs({ minimum_plan_mode: !routineData?.study_preferences.minimum_plan_mode })}
              >
                {routineData?.study_preferences.minimum_plan_mode ? 'Minimum plan: ON' : 'Minimum plan mode'}
              </button>
            </div>
          </div>

          <div className="card">
            <h3>Learning targets & feasibility</h3>
            {targets.map((tg) => (
              <div key={tg.id} className="p-2 border-2 border-[var(--bd)] rounded-lg mb-2 bg-[var(--bg)]">
                <div className="flex justify-between items-center gap-2">
                  <b className="text-sm">{tg.title}</b>
                  <span className={`chip ${tg.feasibility.status === 'Feasible' ? 'ok' : tg.feasibility.status === 'Tight' ? 'warn' : 'bad'}`}>
                    {tg.feasibility.status}
                  </span>
                </div>
                <small className="mut block mt-1">{tg.feasibility.summary}</small>
                {tg.feasibility.options?.length > 0 && (
                  <small className="block mt-1 text-xs">Options: {tg.feasibility.options.slice(0, 2).join(' · ')}</small>
                )}
              </div>
            ))}

            <form className="grid gap-2 mt-3" onSubmit={addTarget}>
              <input type="text" required placeholder="New target (e.g. Power BI)" value={targetForm.title} onChange={(e) => setTargetForm({ ...targetForm, title: e.target.value })} />
              <div className="grid grid-cols-2 gap-2">
                <input type="number" required placeholder="Hours needed" value={targetForm.total_hours_needed} onChange={(e) => setTargetForm({ ...targetForm, total_hours_needed: e.target.value })} />
                <input type="number" required placeholder="Finish in N days" value={targetForm.value} onChange={(e) => setTargetForm({ ...targetForm, value: e.target.value })} />
              </div>
              <button className="btn s">Check feasibility & save</button>
            </form>
          </div>
        </div>
      </div>

      <Modal open={lifeModal} onClose={() => setLifeModal(false)} title="Life happens: Reschedule with Preview">
        <div className="grid gap-3">
          <div className="flex gap-2">
            <input
              type="text"
              placeholder='Quick add: "Function Saturday 10 to 6"'
              value={quickSentence}
              onChange={(e) => setQuickSentence(e.target.value)}
            />
            <button type="button" className="btn s g" onClick={parseQuick}>
              Parse
            </button>
          </div>
          <div className="grid sm:grid-cols-2 gap-2">
            <input type="text" value={lifeForm.title} onChange={(e) => setLifeForm({ ...lifeForm, title: e.target.value })} placeholder="Event title" />
            <select value={lifeForm.kind} onChange={(e) => setLifeForm({ ...lifeForm, kind: e.target.value })}>
              <option value="function">Function / family</option>
              <option value="trip">Trip</option>
              <option value="unwell">Unwell / low energy</option>
              <option value="extra_class">Extra class</option>
              <option value="custom">Custom</option>
            </select>
            <input type="date" value={lifeForm.start_date} onChange={(e) => setLifeForm({ ...lifeForm, start_date: e.target.value })} />
            <div className="grid grid-cols-2 gap-2">
              <input type="time" value={lifeForm.start_time} onChange={(e) => setLifeForm({ ...lifeForm, start_time: e.target.value })} />
              <input type="time" value={lifeForm.end_time} onChange={(e) => setLifeForm({ ...lifeForm, end_time: e.target.value })} />
            </div>
          </div>
          <button type="button" className="btn" onClick={runPreview}>
            Preview affected tasks
          </button>

          {preview && (
            <div className="grid gap-2 p-3 border-2 border-[var(--bd)] rounded-lg bg-[var(--bg)]">
              <b className="text-sm">{preview.why_changed}</b>
              {preview.moved_tasks.map((m, i) => (
                <div key={i} className="text-xs flex justify-between">
                  <span>{m.title}</span>
                  <span className="chip ok">
                    {m.from_date} → {m.to_date}
                  </span>
                </div>
              ))}
              {preview.unfit_tasks.map((u, i) => (
                <div key={i} className="text-xs flex justify-between text-[var(--bad)]">
                  <span>{u.title}</span>
                  <span className="chip bad">{u.reason}</span>
                </div>
              ))}
              <button type="button" className="btn" onClick={confirmLife}>
                Confirm & apply reschedule
              </button>
            </div>
          )}
        </div>
      </Modal>

      <Modal open={routineModal} onClose={() => setRoutineModal(false)} title="Routine, Study Preferences & Class Timetable">
        {routineData && (
          <div className="grid gap-4">
            <div className="grid sm:grid-cols-2 gap-2 text-sm">
              <label className="font-semibold">
                Max study hours / day
                <input
                  type="number"
                  step="0.5"
                  value={routineData.study_preferences.max_study_hours_per_day}
                  onChange={(e) => savePrefs({ max_study_hours_per_day: Number(e.target.value) })}
                />
              </label>
              <label className="font-semibold">
                Buffer reserved (min)
                <input
                  type="number"
                  value={routineData.study_preferences.buffer_minutes}
                  onChange={(e) => savePrefs({ buffer_minutes: Number(e.target.value) })}
                />
              </label>
            </div>
            <div>
              <b className="text-sm block mb-1">Upload weekly class timetable CSV (day, start_time, end_time, label):</b>
              <input type="file" accept=".csv" onChange={uploadTimetable} />
            </div>
            <div>
              <b className="text-sm block mb-1">Active weekly classes ({routineData.timetable_slots.length} slots)</b>
              <div className="grid gap-1 max-h-40 overflow-auto text-xs">
                {routineData.timetable_slots.map((s) => (
                  <div key={s.id} className="p-1.5 border border-[var(--ln)] rounded">
                    Day {s.day_of_week} · {s.start_time}-{s.end_time} · {s.label}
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
