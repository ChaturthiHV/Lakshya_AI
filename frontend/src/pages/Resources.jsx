import PageHeader from '../components/PageHeader'
import { useEffect, useState } from 'react'
import { get } from '../lib/api'
import { Card } from '../components/ui'
export default function Resources() {
  const [tab, setTab] = useState('Link'), [rows, setRows] = useState([])
  useEffect(() => { get('/api/resources').then(setRows) }, [])
  const list = rows.filter(r => r.type === tab)
  return <><PageHeader title="Resources" />
    <div role="tablist" className="flex gap-6 border-b border-line mb-4">{['Link', 'Project', 'Course'].map(t => <button key={t} role="tab" aria-selected={t === tab} onClick={() => setTab(t)} className={`min-h-[44px] font-semibold ${t === tab ? 'text-primary border-b-2 border-primary' : 'text-ink-soft'}`}>{t}s</button>)}</div>
    {list.length ? <div className="grid md:grid-cols-2 gap-4">{list.map((r, i) => <Card key={i}><h3 className="text-lg">{r.title}</h3>
      <div className="flex flex-wrap gap-2 my-3 items-center"><span className="px-3 h-6 rounded-full bg-primary-tint text-primary text-xs font-semibold grid place-items-center">{r.level}</span>{r.hours && <span className="font-mono text-sm">{r.hours}h</span>}<span className="px-3 h-8 rounded-full bg-surface border border-line text-sm grid place-items-center">{r.skill}</span></div>
      {r.url ? <a className="text-primary font-semibold" href={r.url}>Open resource</a> : <span className="text-sm text-ink-soft">Link pending verification</span>}</Card>)}</div>
      : <p className="text-ink-soft">Nothing here yet. An admin can add items from the Admin page.</p>}</>
}
