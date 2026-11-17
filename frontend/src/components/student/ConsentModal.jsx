import { useState } from 'react'
import { getConsent, saveConsent } from '../../api/student/auth'
import useAsync from '../../hooks/useAsync'
import useAuth from '../../hooks/useAuth'
import Alert from '../ui/Alert'
import Button from '../ui/Button'
import Modal from '../ui/Modal'
import Spinner from '../ui/Spinner'

// Shown at first login (feature A3). The wording comes from the backend (data/consent/consent_text.md).
export default function ConsentModal({ onDone }) {
  const { refresh } = useAuth()
  const { data, loading, error } = useAsync(getConsent, [])
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  async function choose(allowed) {
    setBusy(true)
    setErr(null)
    try {
      await saveConsent(allowed)
      await refresh()
      onDone?.()
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <Modal title="Before you start" dismissible={false}>
      {loading && <Spinner label="Loading…" />}
      {error && <Alert tone="error">{error.message}</Alert>}
      {data && (
        <>
          <div className="space-y-2 whitespace-pre-line text-[13px] leading-relaxed text-ink/80">
            {data.text}
          </div>
          <p className="mt-3 text-[12px] text-ink/60">
            You can opt out of Gemini and still use the planner. You can change this later in your profile.
          </p>
          {err && (
            <Alert tone="error" className="mt-3">
              {err}
            </Alert>
          )}
          <div className="mt-5 flex flex-wrap justify-end gap-3">
            <Button variant="outline" disabled={busy} onClick={() => choose(false)}>
              Opt out of Gemini
            </Button>
            <Button disabled={busy} onClick={() => choose(true)}>
              Allow Gemini
            </Button>
          </div>
        </>
      )}
    </Modal>
  )
}
