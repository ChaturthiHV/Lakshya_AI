import { useState } from 'react'
import { api } from '../api'

const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ''}` : `${m}m`)
const dayLabel = (iso, today) => {
  const d = new Date(`${iso}T00:00:00`)
  const t = new Date(`${today}T00:00:00`)
  const diff = Math.round((d - t) / 86400000)
  if (diff === 0) return 'Today'
  if (diff === 1) return 'Tomorrow'
  return d.toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
}

const KIND = {
  academic: { label: 'Study', color: 'var(--ac)' },
  learning: { label: 'Skill', color: 'var(--ok)' },
  career: { label: 'Career', color: 'var(--ac2)' },
}

// how each mode reads on the day row
const MODE = {
  crunch: { label: 'Test time: academics only', tone: 'var(--bad)' },
  exam: { label: 'Revision week: subjects only', tone: 'var(--bad)' },
  exam_near: { label: 'Test soon: academics lead', tone: 'var(--ac)' },
  exam_ahead: { label: 'Test ahead: more academics', tone: 'var(--ac)' },
  drive: { label: 'Drive near: shared time', tone: 'var(--ac2)' },
  normal: { label: 'Balanced', tone: 'var(--ok)' },
}

/**
 * AI planner. Looks at the timetable, the internals and exams in the calendar, the subjects and the skill goals,
 * and shows a plan that favours academics as a test gets close. Nothing is saved until the student applies it, and the
 * student's own tasks are never changed.
 */
export function AiPlanner({ today, toast, onChanged }) {
  const [days, setDays] = useState(7)
  const [plan, setPlan] = useState(null)
  const [advice, setAdvice] = useState(null)
  const [busy, setBusy] = useState('')
  const [moved, setMoved] = useState([]) // alerts from the last saved plan: skill time that moved to another day

  const loadAdvice = async () => {
    setBusy('advice')
    try {
      setAdvice(await api('/api/student/planning/calendar/ai-suggestions', { method: 'POST' }))
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const applyAdvice = async (s) => {
    if (!s.action_type) return
    setBusy(s.id)
    try {
      const res = await api('/api/student/planning/calendar/ai-suggestions/apply', {
        method: 'POST',
        body: { action_type: s.action_type, action_payload: s.action_payload || {} },
      })
      toast(res.note || 'Suggestion applied')
      onChanged?.()
      loadAdvice()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  // a phone / desktop notification as well, when the student allowed them
  const notify = (alerts) => {
    if (!alerts?.length || typeof Notification === 'undefined') return
    const send = () => new Notification('Skill time moved to the next day', { body: alerts[0].message, tag: 'lakshya-plan-moved' })
    if (Notification.permission === 'granted') send()
    else if (Notification.permission === 'default') Notification.requestPermission().then((p) => p === 'granted' && send())
  }

  const run = async (kind) => {
    setBusy(kind)
    try {
      const res = await api(`/api/student/planning/planner/auto/${kind}`, { method: 'POST', body: { days } })
      if (kind === 'preview') setPlan(res)
      else {
        toast(res.why_changed || 'Plan saved.')
        setMoved(res.alerts || [])
        notify(res.alerts)
        setPlan(null)
        onChanged?.()
      }
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const fillBreaks = async () => {
    setBusy('breaks')
    try {
      const res = await api('/api/student/planning/planner/class-breaks/apply', { method: 'POST', body: { days } })
      toast(res.note)
      setPlan(null)
      onChanged?.()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const clearAi = async () => {
    if (!window.confirm('Remove every task the AI planner made that is still waiting? Your own tasks and finished tasks stay.')) return
    setBusy('clear')
    try {
      const res = await api('/api/student/planning/planner/auto', { method: 'DELETE' })
      toast(`${res.removed} AI task(s) removed`)
      setPlan(null)
      onChanged?.()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const tot = plan?.totals

  return (
    <div className="card grid gap-3" style={{ borderLeft: '6px solid var(--ac)' }}>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <b className="text-sm block">AI planner</b>
          <small className="mut">
            Plans around your daily routine (sleep, meals, travel and free time are never moved), your timetable and internals, and your career-goal skills, courses and projects.
            The week before an internal is subjects only; skill time that gets pushed out moves to the next day and you are alerted. Empty gaps between your classes get a skill to learn. Your own tasks are never changed.
          </small>
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          <select className="w-auto text-sm" value={days} onChange={(e) => { setDays(Number(e.target.value)); setPlan(null) }} aria-label="How many days to plan" disabled={!!busy}>
            {[3, 7, 14].map((n) => (
              <option key={n} value={n}>
                Next {n} days
              </option>
            ))}
          </select>
          <button type="button" className="btn s" disabled={!!busy} onClick={() => run('preview')}>
            {busy === 'preview' ? 'Planning...' : plan ? 'Plan again' : 'Plan my days'}
          </button>
        </div>
      </div>

      {plan && (
        <div className="grid gap-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <b className="text-sm">{plan.summary}</b>
            {tot.academic_pct != null && (
              <span className="clean-chip">
                {tot.academic_pct}% study · {100 - tot.academic_pct}% skills
              </span>
            )}
          </div>

          {(plan.alerts || []).map((a, i) => (
            <div key={`${a.from_date}-${i}`} className="alert text-sm font-semibold" role="alert">
              {a.message}
            </div>
          ))}

          {plan.notes.map((n) => (
            <div key={n} className="p-2.5 rounded-xl border-2 border-dashed border-[var(--ln)] text-sm">
              {n}
            </div>
          ))}

          <div className="grid gap-1.5">
            {plan.days.map((d) => {
              const total = d.academic_min + d.skills_min
              const mode = MODE[d.mode] || MODE.normal
              return (
                <details key={d.date} className="rounded-xl border-2 px-2.5 py-2" style={{ borderColor: 'var(--ln)', background: 'var(--pa)' }}>
                  <summary className="cursor-pointer grid gap-1.5">
                    <span className="flex items-center justify-between gap-2">
                      <b className="text-sm">{dayLabel(d.date, today)}</b>
                      <small className="font-bold" style={{ color: mode.tone }}>
                        {mode.label}
                      </small>
                    </span>
                    {total > 0 ? (
                      <span className="flex items-center gap-2">
                        <span className="flex h-2.5 flex-1 overflow-hidden rounded-full" style={{ background: 'var(--ln)' }} aria-hidden="true">
                          <span style={{ width: `${(d.academic_min / total) * 100}%`, background: 'var(--ac)' }} />
                          <span style={{ width: `${(d.skills_min / total) * 100}%`, background: 'var(--ok)' }} />
                        </span>
                        <small className="mut shrink-0">
                          {fmtMin(d.academic_min)} study{d.skills_min ? ` · ${fmtMin(d.skills_min)} skills` : ''}
                        </small>
                      </span>
                    ) : (
                      <small className="mut">{d.skip_reason || 'Nothing added.'}</small>
                    )}
                  </summary>
                  <div className="grid gap-1.5 mt-2">
                    <small className="mut">{d.reason}</small>
                    {(d.moved_to_next_day || []).map((m) => (
                      <small key={m.title} className="font-bold" style={{ color: 'var(--bad)' }}>
                        {m.title} ({fmtMin(m.minutes)}) moves to {dayLabel(m.to, today)}: {m.reason}.
                      </small>
                    ))}
                    {d.tasks.map((t, i) => (
                      <div key={`${t.title}-${i}`} className="flex items-center gap-2 text-sm" style={{ borderLeft: `5px solid ${(KIND[t.kind] || KIND.academic).color}`, paddingLeft: 8 }}>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate font-semibold">{t.title}</span>
                          <small className="mut">{t.why}</small>
                        </span>
                        <small className="shrink-0 mut">{fmtMin(t.minutes)}</small>
                      </div>
                    ))}
                  </div>
                </details>
              )
            })}
          </div>

          {(plan.class_breaks || []).length > 0 && (
            <div className="grid gap-1.5 rounded-xl border-2 px-2.5 py-2" style={{ borderColor: 'var(--ok)', background: 'var(--pa)' }}>
              <b className="text-sm">Skills in your breaks between classes</b>
              {plan.class_breaks.map((b, i) => (
                <div key={`${b.date}-${b.start}-${i}`} className="flex items-center gap-2 text-sm" style={{ borderLeft: '5px solid var(--ok)', paddingLeft: 8 }}>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">{b.title}</span>
                    <small className="mut">
                      {dayLabel(b.date, today)} · {b.start} – {b.end}
                    </small>
                  </span>
                  <small className="shrink-0 mut">{fmtMin(b.minutes)}</small>
                </div>
              ))}
            </div>
          )}
          {(plan.class_break_notes || []).map((n) => (
            <div key={n} className="p-2.5 rounded-xl border-2 border-dashed border-[var(--ln)] text-sm">
              {n}
            </div>
          ))}

          <div className="flex flex-wrap items-center gap-2">
            <button type="button" className="btn" disabled={!!busy || (!tot.tasks && !(plan.class_breaks || []).length)} onClick={() => run('apply')}>
              {busy === 'apply' ? 'Saving...' : 'Use this plan'}
            </button>
            <button type="button" className="btn s g" disabled={!!busy} onClick={() => setPlan(null)}>
              Not now
            </button>
            <small className="mut">Replaces the tasks this planner made before. Times are chosen by your timetable, and you can move or edit any task.</small>
          </div>
        </div>
      )}

      {!plan && moved.length > 0 && (
        <div className="grid gap-1.5" role="status">
          {moved.map((a, i) => (
            <div key={`${a.from_date}-${i}`} className="alert text-sm font-semibold">
              {a.message}
            </div>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className="btn s" disabled={!!busy} onClick={fillBreaks} title="Puts a skill into every empty gap of 25 minutes or more between two classes">
          {busy === 'breaks' ? 'Filling...' : 'Fill my class breaks with skills'}
        </button>
        <button type="button" className="btn s g" disabled={!!busy} onClick={loadAdvice}>
          {busy === 'advice' ? 'Analyzing...' : advice ? 'Refresh problem advice' : 'Suggest better calendar'}
        </button>
        <button type="button" className="btn s g" disabled={!!busy} onClick={clearAi}>
          Remove AI-planned tasks
        </button>
      </div>

      {advice && (
        <div className="grid gap-2 pt-2 border-t border-dashed border-[var(--ln)]">
          <div className="flex items-center justify-between gap-2">
            <b className="text-sm">Calendar advice for all your problems</b>
            <button type="button" className="text-xs underline" onClick={() => setAdvice(null)}>Hide</button>
          </div>
          <small>{advice.summary}</small>
          {(advice.suggestions || []).slice(0, 4).map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[var(--ln)] p-2 bg-[var(--pa)] text-xs">
              <div className="min-w-0 flex-1">
                <b className="block">{s.title}</b>
                <span className="mut">{s.reason}</span>
              </div>
              {s.action_type && (
                <button type="button" className="btn s shrink-0" disabled={!!busy} onClick={() => applyAdvice(s)}>
                  {s.action_label || 'Apply'}
                </button>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}
