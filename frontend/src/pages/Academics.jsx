import PageHeader from '../components/PageHeader'
import { useEffect, useState } from 'react'
import { get } from '../lib/api'
import { Card, ProgressRing } from '../components/ui'
export default function Academics() {
  const [rows, setRows] = useState([])
  useEffect(() => { get('/api/academics').then(setRows) }, [])
  return <><PageHeader title="Academics" />{rows.length ? <div className="grid md:grid-cols-2 gap-4">{rows.map(r => <Card key={r.code} className="flex items-center gap-4">
    {r.percent !== null ? <ProgressRing value={r.percent} label={`${r.percent}%`} danger={r.shortage} /> : <span className="text-sm text-ink-soft w-24">No attendance entered</span>}
    <div><h3 className="text-lg">{r.subject}</h3><p className="font-mono text-sm">Exam {r.exam_date}</p>
      {r.percent !== null && <p className="text-sm text-ink-soft">{r.shortage ? 'Below 75%. Attending the next few classes brings this back up.' : 'Above the 75% line.'}</p>}</div></Card>)}</div>
    : <p className="text-ink-soft">No subjects yet. Set up your plan first.</p>}</>
}
