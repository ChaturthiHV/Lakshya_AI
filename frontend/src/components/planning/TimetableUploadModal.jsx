import { useState, useRef } from 'react'
import Modal from '../ui/Modal'
import Button from '../ui/Button'
import Alert from '../ui/Alert'
import Spinner from '../ui/Spinner'
import { uploadTimetable } from '../../api/planning/calendar'

export default function TimetableUploadModal({ open, onClose, onExtracted }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [result, setResult] = useState(null)
  const fileInputRef = useRef(null)

  function handleFileChange(e) {
    const selected = e.target.files?.[0]
    if (!selected) return
    setFile(selected)
    setError(null)
    setResult(null)
    const reader = new FileReader()
    reader.onload = () => setPreview(reader.result)
    reader.readAsDataURL(selected)
  }

  async function handleUpload() {
    if (!file) {
      setError('Please select an image or photo first.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      const res = await uploadTimetable(file)
      setResult(res)
      if (onExtracted) onExtracted(res)
    } catch (err) {
      setError(err.message || 'Failed to extract timetable.')
    } finally {
      setBusy(false)
    }
  }

  function handleClose() {
    setFile(null)
    setPreview(null)
    setError(null)
    setResult(null)
    onClose()
  }

  return (
    <Modal open={open} onClose={handleClose} title="Upload Timetable & Academic Calendar" size="lg">
      <div className="space-y-4">
        <p className="text-[13px] text-ink/75 leading-relaxed">
          Upload a photo of your <b>college timetable</b> or <b>academic calendar</b>. It can be a printout, a noticeboard photo, or a handwritten schedule. Our Vision AI extracts your classes and exam dates, and dynamically schedules your learning around your busy hours!
        </p>

        {error && <Alert tone="error">{error}</Alert>}

        {result ? (
          <div className="rounded-2xl border border-emerald-200 bg-emerald-50/60 p-4 space-y-2">
            <div className="flex items-center gap-2 text-emerald-800 font-semibold text-[14px]">
              <span>✓ Successfully Extracted & Applied!</span>
            </div>
            <p className="text-[13px] text-emerald-900">
              Extracted <b>{result.saved_periods} weekly class/lab periods</b> and{' '}
              <b>{result.calendar_events_found} academic calendar dates</b>.
            </p>
            <p className="text-[12px] text-emerald-700">
              Your 24-hour calendar has been automatically updated with classes, free blocks, and tailored learning slots.
            </p>
            <div className="pt-2 flex justify-end">
              <Button onClick={handleClose} size="sm">
                View 24-Hour Schedule
              </Button>
            </div>
          </div>
        ) : (
          <>
            <div
              onClick={() => fileInputRef.current?.click()}
              className="cursor-pointer rounded-2xl border-2 border-dashed border-brand-200 hover:border-lk-btn p-6 text-center transition bg-brand-50/30 hover:bg-brand-50/60"
            >
              <input
                ref={fileInputRef}
                type="file"
                accept="image/*,.pdf"
                className="hidden"
                onChange={handleFileChange}
              />
              {preview ? (
                <div className="space-y-3">
                  <img
                    src={preview}
                    alt="Timetable Preview"
                    className="max-h-56 mx-auto rounded-xl object-contain shadow-xs border border-brand-100"
                  />
                  <p className="text-[12px] font-medium text-navy">{file?.name}</p>
                  <p className="text-[11px] text-brand-600 underline">Click to choose another photo</p>
                </div>
              ) : (
                <div className="space-y-2">
                  <div className="text-3xl">📷</div>
                  <p className="text-[13.5px] font-semibold text-navy">
                    Click to upload timetable or academic calendar photo
                  </p>
                  <p className="text-[11.5px] text-ink/60">
                    Supports printouts, mobile captures, written notes (PNG, JPG, JPEG)
                  </p>
                </div>
              )}
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" onClick={handleClose} disabled={busy}>
                Cancel
              </Button>
              <Button onClick={handleUpload} disabled={!file || busy}>
                {busy ? <Spinner size="sm" label="Extracting timetable…" /> : 'Extract & Apply to Calendar'}
              </Button>
            </div>
          </>
        )}
      </div>
    </Modal>
  )
}
