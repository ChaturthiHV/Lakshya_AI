import PageHeader from '../components/PageHeader'
import { useState } from 'react'
import { post } from '../lib/api'
import { Button, Card } from '../components/ui'
const COLS = [['must', 'Must have', 'bg-gold-tint'], ['good', 'Good to have', 'bg-primary-tint'], ['covered', 'Already covered', 'bg-ok-bg']]
export default function JdAnalyzer() {
  const [text, setText] = useState(''), [res, setRes] = useState(null), [busy, setBusy] = useState(false)
  async function run() { setBusy(true); setRes(await post('/api/jd', { text })); setBusy(false) }
  return <><PageHeader title="JD Analyzer" /><div className="grid lg:grid-cols-2 gap-4">
    <Card><label htmlFor="jd" className="font-semibold">Paste a job description</label>
      <textarea id="jd" value={text} onChange={e => setText(e.target.value)} rows={10} className="w-full mt-2 p-3 rounded-ctl border border-line bg-card" />
      <Button className="mt-3" onClick={run} disabled={!text.trim() || busy}>Analyze skills</Button></Card>
    <div className="grid gap-3">{busy ? [1, 2, 3].map(i => <div key={i} className="h-20 rounded-card bg-surface animate-pulse" />) : res ? COLS.map(([k, l, c]) => <div key={k} className={`rounded-card p-4 border border-line ${c}`}><h3 className="text-base">{l}</h3>
      <div className="flex flex-wrap gap-2 mt-2">{res[k].length ? res[k].map(s => <span key={s} className="px-3 h-8 rounded-full bg-card border border-line text-sm grid place-items-center">{s}</span>) : <span className="text-sm text-ink-soft">None found</span>}</div></div>) : <p className="text-ink-soft">Results appear here. Review them before saving.</p>}</div></div></>
}
