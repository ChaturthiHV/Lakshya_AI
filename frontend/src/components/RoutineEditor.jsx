import { useEffect, useState } from 'react'
import { api } from '../api'

const KINDS = [
  ['college_day', 'College day'],
  ['weekend', 'Weekend'],
  ['holiday', 'Holiday'],
]

// [label, time field, minutes field | null]
const QUESTIONS = [
  ['What time do you wake up?', 'wake_time', null],
  ['When do you bath and get ready?', 'bath_get_ready_start', 'bath_get_ready_mins'],
  ['When is breakfast?', 'breakfast_time', 'breakfast_mins'],
  ['When is lunch?', 'lunch_time', 'lunch_mins'],
  ['When are evening snacks?', 'snacks_time', 'snacks_mins'],
  ['When is dinner?', 'dinner_time', 'dinner_mins'],
  ['When is your free time (rest, phone, friends)? Nothing is planned in it.', 'free_time_start', 'free_time_mins'],
  ['What time do you go to sleep? (after midnight is fine)', 'sleep_time', null],
]

const NUMBER_FIELDS = ['bath_get_ready_mins', 'breakfast_mins', 'lunch_mins', 'snacks_mins', 'dinner_mins', 'free_time_mins', 'travel_to_mins', 'travel_from_mins']

const errText = (err) => {
  const d = err?.payload?.detail
  if (Array.isArray(d) && d[0]?.msg) return String(d[0].msg).replace(/^Value error, /, '')
  return err?.message || 'Could not save'
}

/** Basic daily-routine questions with defaults already filled in, one set per kind of day. */
export function RoutineEditor({ profiles, toast, onSaved }) {
  const [kind, setKind] = useState('college_day')
  const [forms, setForms] = useState(profiles)
  const [saving, setSaving] = useState(false)

  useEffect(() => setForms(profiles), [profiles])

  const f = forms[kind]
  const patch = (k, v) => setForms((all) => ({ ...all, [kind]: { ...all[kind], [k]: v } }))

  const payload = (k) => {
    const { saved, inherited_from, ...rest } = forms[k]
    NUMBER_FIELDS.forEach((n) => (rest[n] = Number(rest[n]) || 0))
    rest.back_home_time = rest.back_home_time || null
    return { ...rest, profile_kind: k }
  }

  const save = async (kinds) => {
    setSaving(true)
    try {
      for (const k of kinds) await api('/api/student/planning/routine', { method: 'PUT', body: payload(k) })
      toast(kinds.length > 1 ? 'Routine saved for all days' : 'Routine saved')
      onSaved?.()
    } catch (err) {
      toast(errText(err))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="grid gap-3">
      <div className="flex flex-wrap gap-2">
        {KINDS.map(([k, label]) => (
          <button key={k} type="button" className={`btn s ${kind === k ? '' : 'g'}`} onClick={() => setKind(k)}>
            {label}
            {forms[k]?.saved && !forms[k]?.inherited_from ? ' ✓' : ''}
          </button>
        ))}
      </div>
      <small className="mut">
        Sleep, meals, bath and free time are never moved. Study and skills are planned only in the time left.{' '}
        {kind === 'college_day' && 'Days with classes. Your class timetable is added on top of this.'}
        {kind === 'weekend' && 'Saturday and Sunday.'}
        {kind === 'holiday' && 'Days marked as a holiday or fest in your calendar, with lunch and meals at home.'}
        {!f.saved && ' Nothing is saved yet. Enter your own times and save once: they apply to every day.'}
        {f.inherited_from && ` Using your ${KINDS.find((x) => x[0] === f.inherited_from)[1].toLowerCase()} routine. Save here only if these days are different.`}
        {' '}To change just one date, drag the block on the wheel.
      </small>

      <div className="grid gap-2">
        {QUESTIONS.map(([label, tf, mf]) => (
          <div key={tf} className="flex flex-wrap items-center gap-x-3 gap-y-1 text-sm">
            <span className="font-semibold" style={{ flex: '1 1 220px', minWidth: 0 }}>{label}</span>
            <input type="time" value={f[tf]} onChange={(e) => patch(tf, e.target.value)} style={{ width: 120 }} />
            {mf ? (
              <label className="flex items-center gap-1 text-xs mut">
                <input type="number" min="0" max="180" value={f[mf]} onChange={(e) => patch(mf, e.target.value)} style={{ width: 64 }} />
                min
              </label>
            ) : (
              <span className="hidden" />
            )}
          </div>
        ))}
        {kind === 'college_day' && (
          <div className="grid sm:grid-cols-2 gap-2 text-sm">
            <label className="font-semibold">
              Leave home for college at
              <input type="time" value={f.leave_home_time || ''} onChange={(e) => patch('leave_home_time', e.target.value)} />
            </label>
            <label className="font-semibold">
              Travel to college (min)
              <input type="number" min="0" value={f.travel_to_mins} onChange={(e) => patch('travel_to_mins', e.target.value)} />
            </label>
            <label className="font-semibold">
              Back home at (leave empty if it changes)
              <input type="time" value={f.back_home_time || ''} onChange={(e) => patch('back_home_time', e.target.value)} />
            </label>
            <label className="font-semibold">
              Travel back home (min)
              <input type="number" min="0" value={f.travel_from_mins} onChange={(e) => patch('travel_from_mins', e.target.value)} />
            </label>
          </div>
        )}
      </div>

      <div className="flex flex-wrap gap-2">
        <button type="button" className="btn s" disabled={saving} onClick={() => save([kind])}>
          Save {KINDS.find((x) => x[0] === kind)[1].toLowerCase()}
        </button>
        <button type="button" className="btn s g" disabled={saving} onClick={() => save(KINDS.map((x) => x[0]))}>
          Save all three
        </button>
      </div>
    </div>
  )
}
