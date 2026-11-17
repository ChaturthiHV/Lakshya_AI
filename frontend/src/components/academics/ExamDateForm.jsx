import { useState } from 'react'
import Alert from '../ui/Alert'
import Button from '../ui/Button'
import Field from '../ui/Field'

const FIELDS = [
  'difficulty',
  'internal_score',
  'assignment_score',
  'exam_date',
  'internal_date',
  'assignment_date',
]

// Subject inputs (feature 27): difficulty, scores, exam / internal / assignment dates.
export default function ExamDateForm({ subject, onSave }) {
  const [v, setV] = useState(() => Object.fromEntries(FIELDS.map((f) => [f, subject[f] ?? ''])))
  const [errors, setErrors] = useState({})
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState(null)
  const set = (k) => (e) => setV((p) => ({ ...p, [k]: e.target.value }))

  function validate() {
    const e = {}
    if (v.difficulty && !['Easy', 'Medium', 'Hard'].includes(v.difficulty))
      e.difficulty = 'Pick Easy, Medium or Hard'
    ;['internal_score', 'assignment_score'].forEach((k) => {
      if (v[k] !== '' && (Number.isNaN(Number(v[k])) || Number(v[k]) < 0)) e[k] = 'Enter a number, 0 or more'
    })
    ;['exam_date', 'internal_date', 'assignment_date'].forEach((k) => {
      if (v[k] && Number.isNaN(Date.parse(v[k]))) e[k] = 'Enter a valid date'
    })
    setErrors(e)
    return Object.keys(e).length === 0
  }

  async function submit(ev) {
    ev.preventDefault()
    if (!validate()) return
    setBusy(true)
    setMsg(null)
    const body = Object.fromEntries(
      FIELDS.map((k) => [k, v[k] === '' ? null : k.endsWith('score') ? Number(v[k]) : v[k]]),
    )
    try {
      await onSave(body)
      setMsg({ tone: 'success', text: 'Saved.' })
    } catch (err) {
      setMsg({ tone: 'error', text: err.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <form onSubmit={submit} className="mt-3 grid gap-3 sm:grid-cols-2">
      <Field
        as="select"
        id={`d-${subject.subject_id}`}
        label="Difficulty"
        value={v.difficulty}
        onChange={set('difficulty')}
        error={errors.difficulty}
      >
        <option value="">Not set</option>
        <option>Easy</option>
        <option>Medium</option>
        <option>Hard</option>
      </Field>
      <Field
        id={`is-${subject.subject_id}`}
        type="number"
        min="0"
        step="any"
        label="Internal score"
        value={v.internal_score}
        onChange={set('internal_score')}
        error={errors.internal_score}
      />
      <Field
        id={`as-${subject.subject_id}`}
        type="number"
        min="0"
        step="any"
        label="Assignment score"
        value={v.assignment_score}
        onChange={set('assignment_score')}
        error={errors.assignment_score}
      />
      <Field
        id={`ed-${subject.subject_id}`}
        type="date"
        label="Exam date"
        value={v.exam_date}
        onChange={set('exam_date')}
        error={errors.exam_date}
      />
      <Field
        id={`id-${subject.subject_id}`}
        type="date"
        label="Internal test date"
        value={v.internal_date}
        onChange={set('internal_date')}
        error={errors.internal_date}
      />
      <Field
        id={`ad-${subject.subject_id}`}
        type="date"
        label="Assignment due date"
        value={v.assignment_date}
        onChange={set('assignment_date')}
        error={errors.assignment_date}
      />
      <div className="flex items-center gap-3 sm:col-span-2">
        <Button type="submit" size="sm" disabled={busy}>
          {busy ? 'Saving…' : 'Save'}
        </Button>
        {msg && (
          <Alert tone={msg.tone} className="py-1.5">
            {msg.text}
          </Alert>
        )}
      </div>
    </form>
  )
}
