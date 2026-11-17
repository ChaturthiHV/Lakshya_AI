import { useState } from 'react'
import { getAttendance, saveAttendance } from '../../api/academics/attendance'
import AttendanceBar from '../../components/academics/AttendanceBar'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import Field from '../../components/ui/Field'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

function Row({ item, onSaved }) {
  const [held, setHeld] = useState(item.held ?? 0)
  const [attended, setAttended] = useState(item.attended ?? 0)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const invalid = Number(attended) > Number(held) || Number(held) < 0 || Number(attended) < 0

  async function save() {
    setBusy(true)
    setErr(null)
    try {
      await saveAttendance(item.subject_id, { held: Number(held), attended: Number(attended) })
      onSaved()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-2">
      <AttendanceBar item={item} />
      <div className="flex flex-wrap items-end gap-3 px-1">
        <Field
          id={`h-${item.subject_id}`}
          type="number"
          min="0"
          label="Classes held"
          value={held}
          onChange={(e) => setHeld(e.target.value)}
          className="w-32"
        />
        <Field
          id={`a-${item.subject_id}`}
          type="number"
          min="0"
          label="Attended"
          value={attended}
          onChange={(e) => setAttended(e.target.value)}
          className="w-32"
        />
        <Button size="sm" disabled={busy || invalid} onClick={save}>
          {busy ? 'Saving…' : 'Update'}
        </Button>
        {invalid && <span className="text-[12px] text-red-600">Attended cannot exceed held.</span>}
        {err && <span className="text-[12px] text-red-600">{err}</span>}
      </div>
    </div>
  )
}

export default function AttendancePage() {
  const { data, loading, error, reload } = useAsync(getAttendance, [])
  if (loading) return <Spinner />
  if (error) return <Alert tone="error">{error.message}</Alert>
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Attendance</h1>
      {!data?.length ? (
        <EmptyState icon="calendar" title="No subjects to track yet">
          Set your branch and semester in your profile first.
        </EmptyState>
      ) : (
        <div className="space-y-6">
          {data.map((i) => (
            <Row key={i.subject_id} item={i} onSaved={reload} />
          ))}
        </div>
      )}
    </div>
  )
}
