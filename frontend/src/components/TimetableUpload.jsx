import { useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Modal } from '../ui'

export const TIMETABLE_ACCEPT = '.pdf,.docx,.xlsx,.xls,.csv,.png,.jpg,.jpeg,.webp,.heic,.heif,image/*'
const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const METHOD_TEXT = {
  table: 'Read exactly from the table in your file.',
  grid: 'Read exactly from the timetable grid in your file.',
  ai: 'Read by AI from the picture/text. Check every row.',
}

/**
 * Upload a class timetable as a PDF, Word, Excel, CSV or a photo/scan (printed or handwritten).
 * The file is read, shown row by row for review, and only saved after the student confirms.
 */
export function TimetableUpload({ onSaved, label = 'Upload / scan timetable', className = 'btn s g cursor-pointer' }) {
  const { toast } = useApp()
  const [busy, setBusy] = useState(false)
  const [review, setReview] = useState(null) // { slots, method, notes }
  const [picked, setPicked] = useState({})
  const [replace, setReplace] = useState(true)
  const [saving, setSaving] = useState(false)

  const onFile = async (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    setBusy(true)
    try {
      const fd = new FormData()
      fd.append('file', f)
      const res = await api('/api/student/planning/timetable/upload-preview', { method: 'POST', body: fd })
      if (!res.slots.length) {
        toast((res.notes && res.notes[0]) || 'Could not find any classes in that file')
        return
      }
      setReview(res)
      const init = {}
      res.slots.forEach((s, i) => {
        init[i] = s.valid
      })
      setPicked(init)
    } catch (err) {
      toast(err.message)
    } finally {
      setBusy(false)
    }
  }

  const edit = (i, patch) => {
    const slots = [...review.slots]
    slots[i] = { ...slots[i], ...patch, valid: true, errors: [] }
    setReview({ ...review, slots })
    setPicked((p) => ({ ...p, [i]: true }))
  }

  const chosen = review ? review.slots.filter((_, i) => picked[i]) : []

  const save = async () => {
    setSaving(true)
    try {
      const res = await api('/api/student/planning/timetable/confirm', {
        method: 'POST',
        body: {
          replace,
          slots: chosen.map((s) => ({
            day_of_week: Number(s.day_of_week),
            start_time: s.start_time,
            end_time: s.end_time,
            label: s.label,
            lab_batch: s.lab_batch || null,
          })),
        },
      })
      toast(`Saved ${res.saved} class slot${res.saved === 1 ? '' : 's'}`)
      setReview(null)
      onSaved?.()
    } catch (err) {
      toast(err.message)
    } finally {
      setSaving(false)
    }
  }

  return (
    <>
      <label className={className}>
        {busy ? 'Reading timetable...' : label}
        <input type="file" className="hidden" accept={TIMETABLE_ACCEPT} onChange={onFile} disabled={busy} />
      </label>

      <Modal open={!!review} onClose={() => setReview(null)} title="Check your timetable">
        {review && (
          <div className="grid gap-3">
            <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-1">
              <b className="text-sm">
                Found {review.slots.length} class slot{review.slots.length === 1 ? '' : 's'}
              </b>
              <small className="mut">{METHOD_TEXT[review.method] || ''}</small>
              {(review.notes || []).map((n, i) => (
                <small key={i} className="mut">
                  {n}
                </small>
              ))}
              <small className="mut">Fix any day, time or name below, untick what is wrong, then save.</small>
            </div>

            <div className="grid gap-1 max-h-[46vh] overflow-auto pr-1">
              {review.slots.map((s, i) => (
                <div key={i} className={`clean-row ${!s.valid ? 'opacity-60' : ''}`} style={{ flexWrap: 'wrap' }}>
                  <input type="checkbox" className="w-auto" checked={!!picked[i]} onChange={(e) => setPicked({ ...picked, [i]: e.target.checked })} />
                  <select value={s.day_of_week} onChange={(e) => edit(i, { day_of_week: Number(e.target.value) })} style={{ width: 'auto' }}>
                    {DAYS.map((d, k) => (
                      <option key={d} value={k}>
                        {d}
                      </option>
                    ))}
                  </select>
                  <input type="time" value={s.start_time} onChange={(e) => edit(i, { start_time: e.target.value })} style={{ width: 108 }} />
                  <input type="time" value={s.end_time} onChange={(e) => edit(i, { end_time: e.target.value })} style={{ width: 108 }} />
                  <input type="text" className="flex-1 min-w-[120px]" value={s.label} onChange={(e) => edit(i, { label: e.target.value })} />
                  {s.lab_batch && <span className="clean-chip">{s.lab_batch}</span>}
                  {!s.valid && <span className="clean-chip bad">{s.errors[0]}</span>}
                  {s.valid && s.confidence === 'low' && <span className="clean-chip warn">check</span>}
                </div>
              ))}
            </div>

            <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
              <input type="checkbox" className="w-auto" checked={replace} onChange={(e) => setReplace(e.target.checked)} />
              Replace my current timetable (untick to add these to it)
            </label>

            <div className="flex flex-wrap gap-2 justify-end">
              <button type="button" className="btn g" onClick={() => setReview(null)}>
                Cancel
              </button>
              <button type="button" className="btn" disabled={!chosen.length || saving} onClick={save}>
                {saving ? 'Saving...' : `Save ${chosen.length} class${chosen.length === 1 ? '' : 'es'}`}
              </button>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}
