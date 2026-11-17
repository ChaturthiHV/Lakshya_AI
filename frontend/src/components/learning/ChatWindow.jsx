import { useEffect, useRef, useState } from 'react'
import Alert from '../ui/Alert'
import Button from '../ui/Button'

// messages: [{ role: 'user' | 'assistant', content }]
export default function ChatWindow({ messages, onSend, busy, error, disabledReason }) {
  const [text, setText] = useState('')
  const endRef = useRef(null)
  useEffect(() => endRef.current?.scrollIntoView({ behavior: 'smooth' }), [messages, busy])

  function submit(e) {
    e.preventDefault()
    const t = text.trim()
    if (!t || busy) return
    setText('')
    onSend(t)
  }

  return (
    <div className="flex h-[520px] flex-col overflow-hidden rounded-2xl border border-brand-100 bg-white shadow-card">
      <div className="flex-1 space-y-3 overflow-y-auto p-4" aria-live="polite">
        {messages.length === 0 && (
          <p className="py-10 text-center text-[13px] text-ink/50">
            Ask about your plan, a missed task, or what to study next.
          </p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <p
              className={`max-w-[85%] whitespace-pre-wrap rounded-2xl px-4 py-2.5 text-[13px] leading-relaxed ${m.role === 'user' ? 'bg-brand text-white' : 'bg-mist text-ink'}`}
            >
              {m.content}
            </p>
          </div>
        ))}
        {busy && <p className="text-[12px] text-ink/50">Thinking…</p>}
        <div ref={endRef} />
      </div>
      {error && (
        <Alert tone="error" className="mx-4 mb-2">
          {error}
        </Alert>
      )}
      {disabledReason && (
        <Alert tone="warning" className="mx-4 mb-2">
          {disabledReason}
        </Alert>
      )}
      <form onSubmit={submit} className="flex gap-2 border-t border-slate-100 p-3">
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          aria-label="Message"
          placeholder="Type a message…"
          disabled={Boolean(disabledReason)}
          className="flex-1 rounded-full border border-slate-200 px-4 py-2 text-[13px] outline-none focus:border-brand focus:ring-2 focus:ring-brand/20 disabled:bg-slate-50"
        />
        <Button type="submit" disabled={busy || !text.trim() || Boolean(disabledReason)}>
          Send
        </Button>
      </form>
    </div>
  )
}
