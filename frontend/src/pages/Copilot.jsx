import PageHeader from '../components/PageHeader'
import { useState } from 'react'
import { post } from '../lib/api'
import { Button } from '../components/ui'
const CHIPS = ['What should I do next?', 'How is my week going?']
export default function Copilot() {
  const [msgs, setMsgs] = useState([]), [q, setQ] = useState(''), [ai, setAi] = useState(false), [busy, setBusy] = useState(false)
  async function send(text) {
    if (!text.trim()) return
    setMsgs(m => [...m, { me: true, t: text }]); setQ(''); setBusy(true)
    try { const r = await post('/api/copilot', { message: text, consent: ai }); setMsgs(m => [...m, { t: r.reply, ai: r.ai }]) }
    catch { setMsgs(m => [...m, { t: 'AI help is busy right now. Your plan still works.' }]) }
    setBusy(false)
  }
  return <div className="flex flex-col h-[calc(100vh-12rem)] min-h-[480px]"><PageHeader title="Copilot" />
    <label className="flex gap-2 items-center text-sm text-ink-soft mb-2"><input type="checkbox" checked={ai} onChange={e => setAi(e.target.checked)} className="w-5 h-5" />Use AI help. Your name and email are never shared.</label>
    <div className="flex-1 overflow-y-auto space-y-3 py-2" aria-live="polite">{msgs.map((m, i) => <div key={i} className={`max-w-[80%] p-3 rounded-card ${m.me ? 'ml-auto bg-primary text-white' : 'bg-card border border-line'}`}>{!m.me && <span className="block text-xs text-ink-soft">{m.ai ? 'AI, based on your data' : 'From your plan'}</span>}{m.t}</div>)}
      {busy && <div className="text-ink-soft" aria-label="Typing">● ● ●</div>}</div>
    <div className="flex gap-2 flex-wrap mb-2">{CHIPS.map(c => <button key={c} onClick={() => send(c)} className="min-h-[44px] px-4 rounded-full border border-line bg-surface text-sm font-semibold">{c}</button>)}</div>
    <div className="flex gap-2"><input value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => e.key === 'Enter' && send(q)} aria-label="Message" className="flex-1 h-12 px-4 rounded-ctl border border-line bg-card" /><Button onClick={() => send(q)}>Send</Button></div></div>
}
