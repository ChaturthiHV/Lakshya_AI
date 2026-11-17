import { useEffect, useState } from 'react'
import { getHistory, sendMessage } from '../../api/learning/copilot'
import ChatWindow from '../../components/learning/ChatWindow'
import Alert from '../../components/ui/Alert'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function CopilotPage() {
  const history = useAsync(getHistory, [])
  const [messages, setMessages] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)
  const [optedOut, setOptedOut] = useState(false)

  useEffect(() => {
    if (history.data) setMessages(history.data)
  }, [history.data])

  async function onSend(text) {
    setMessages((m) => [...m, { role: 'user', content: text }])
    setBusy(true)
    setError(null)
    try {
      const res = await sendMessage(text)
      setMessages((m) => [...m, { role: 'assistant', content: res.reply }])
    } catch (e) {
      if (e.code === 'gemini_opted_out') setOptedOut(true)
      else setError(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (history.loading) return <Spinner />
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-bold text-navy">AI study copilot</h1>
      <Alert tone="info">
        The copilot only sees your skills, levels and task progress under a pseudonymous id. It never sees
        your name, email or USN.
      </Alert>
      <ChatWindow
        messages={messages}
        onSend={onSend}
        busy={busy}
        error={error}
        disabledReason={
          optedOut
            ? 'You have opted out of Gemini, so the copilot is switched off. You can turn it on again in your profile.'
            : null
        }
      />
    </div>
  )
}
