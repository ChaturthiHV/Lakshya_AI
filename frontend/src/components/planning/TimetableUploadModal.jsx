import { useEffect, useRef, useState } from 'react'
import { format, parseISO } from 'date-fns'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import Alert from '../ui/Alert'
import { uploadTimetable } from '../../api/planning/calendar'
import { eventMeta } from './eventStyles'

const MAX_MB = 10

function fmtRange(e) {
  const s = parseISO(e.date)
  if (!e.end_date) return format(s, 'EEE, d MMM yyyy')
  return `${format(s, 'd MMM')} – ${format(parseISO(e.end_date), 'd MMM yyyy')}`
}

export default function TimetableUploadModal({ open, onClose, onExtracted }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const [drag, setDrag] = useState(false)
  const inputRef = useRef(null)

  // Always start from a clean slate when the dialog is opened again.
  useEffect(() => {
    if (open) {
      setFile(null)
      setPreview(null)
      setError(null)
      setResult(null)
      setBusy(false)
    }
  }, [open])

  function pick(selected) {
    if (!selected) return
    if (!/^image\//.test(selected.type) && selected.type !== 'application/pdf') {
      setError('Please choose a photo (PNG, JPG, WEBP) or a PDF.')
      return
    }
    if (selected.size > MAX_MB * 1024 * 1024) {
      setError(`That file is larger than ${MAX_MB} MB. Please upload a smaller photo.`)
      return
    }
    setFile(selected)
    setError(null)
    setResult(null)
    if (selected.type.startsWith('image/')) {
      const reader = new FileReader()
      reader.onload = () => setPreview(reader.result)
      reader.readAsDataURL(selected)
    } else {
      setPreview(null)
    }
  }

  async function handleUpload() {
    if (!file) {
      setError('Choose a timetable or academic calendar photo first.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await uploadTimetable(file)
      setResult(res)
      onExtracted?.(res)
    } catch (err) {
      setError(err.message || 'Could not read that file. Try a clearer, straight-on photo.')
    } finally {
      setBusy(false)
    }
  }

  const events = result?.calendar_events || []

  return (
    <Modal open={open} onClose={busy ? undefined : onClose} title="Upload timetable & academic calendar" size="lg">
      <div className="space-y-4">
        {!result && (
          <p className="text-[13px] leading-relaxed text-ink/75">
            Upload a photo or PDF of your <b>weekly timetable</b>, your <b>academic calendar</b>, or one image that has both. Classes go
            into the hourly day view and exam / internal / holiday dates go onto the month calendar.
          </p>
        )}

        {error && <Alert tone="error">{error}</Alert>}

        {result ? (
          <div className="space-y-4">
            {result.is_sample ? (
              <Alert tone="warning">
                <b>Sample timetable applied.</b> We couldn&apos;t read your image (the reader is unavailable, or you opted out of Gemini),
                so a sample VTU timetable and sample dates were added. Replace them by uploading again later, or edit hours directly in the day
                view.
              </Alert>
            ) : (
              <Alert tone="success">
                <b>Done.</b> Saved {result.saved_periods} weekly {result.saved_periods === 1 ? 'period' : 'periods'} and{' '}
                {result.calendar_events_found} academic {result.calendar_events_found === 1 ? 'date' : 'dates'}.
              </Alert>
            )}

            {!result.is_sample && result.saved_periods === 0 && (
              <p className="text-[12.5px] text-ink/65">No weekly timetable was found in this image, so your saved timetable was left unchanged.</p>
            )}

            {events.length > 0 && (
              <div>
                <h3 className="mb-2 text-[13px] font-semibold text-navy">Academic dates found</h3>
                <ul className="max-h-56 space-y-1.5 overflow-y-auto pr-1">
                  {events.map((e, i) => (
                    <li key={i} className="flex items-center justify-between gap-3 rounded-xl border border-brand-100 bg-white px-3 py-2 text-[12.5px]">
                      <span className="flex min-w-0 items-center gap-2">
                        <span className={`shrink-0 rounded-full border px-2 py-px text-[10.5px] font-semibold ${eventMeta(e.event_type).chip}`}>
                          {eventMeta(e.event_type).label}
                        </span>
                        <span className="truncate font-medium text-navy">{e.title}</span>
                      </span>
                      <span className="shrink-0 text-ink/60">{fmtRange(e)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <div className="flex justify-end pt-1">
              <Button onClick={onClose}>View calendar</Button>
            </div>
          </div>
        ) : (
          <>
            <div
              role="button"
              tabIndex={0}
              onClick={() => inputRef.current?.click()}
              onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && inputRef.current?.click()}
              onDragOver={(e) => {
                e.preventDefault()
                setDrag(true)
              }}
              onDragLeave={() => setDrag(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDrag(false)
                pick(e.dataTransfer.files?.[0])
              }}
              className={`cursor-pointer rounded-2xl border-2 border-dashed p-6 text-center transition focus:outline-none focus-visible:ring-2 focus-visible:ring-lk-blue/40 ${
                drag ? 'border-lk-btn bg-brand-100/60' : 'border-brand-200 bg-brand-50/40 hover:border-lk-blue hover:bg-brand-50'
              }`}
            >
              <input ref={inputRef} type="file" accept="image/*,application/pdf" className="hidden" onChange={(e) => pick(e.target.files?.[0])} />
              {file ? (
                <div className="space-y-2">
                  {preview ? (
                    <img src={preview} alt="Selected file preview" className="mx-auto max-h-56 rounded-xl border border-brand-100 object-contain" />
                  ) : (
                    <div className="text-4xl" aria-hidden="true">
                      📄
                    </div>
                  )}
                  <p className="text-[12.5px] font-semibold text-navy">{file.name}</p>
                  <p className="text-[11.5px] text-lk-btn underline">Choose a different file</p>
                </div>
              ) : (
                <div className="space-y-1.5">
                  <div className="text-3xl" aria-hidden="true">
                    📷
                  </div>
                  <p className="text-[13.5px] font-semibold text-navy">Drop a file here, or click to choose</p>
                  <p className="text-[11.5px] text-ink/60">Printout, notice-board photo or handwritten · PNG, JPG, WEBP or PDF · up to {MAX_MB} MB</p>
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-1">
              <Button variant="outline" onClick={onClose} disabled={busy}>
                Cancel
              </Button>
              <Button onClick={handleUpload} disabled={!file || busy}>
                {busy ? 'Reading your file…' : 'Extract & add to calendar'}
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  )
}
