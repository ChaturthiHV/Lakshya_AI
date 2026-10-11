import PageHeader from '../components/PageHeader'
import { useState } from 'react'
import { post } from '../lib/api'
import { Button, Card } from '../components/ui'
export default function Admin() {
  const [kind, setKind] = useState('resources'), [res, setRes] = useState(null), [err, setErr] = useState('')
  async function upload(e) {
    const f = e.target.files[0]; if (!f) return
    try { setErr(''); setRes(await post('/api/admin/import', { kind, csv_text: await f.text() })) } catch (x) { setErr('Import failed. Check you are an admin and the file is a CSV.') }
  }
  return <><PageHeader title="Admin: CSV import" /><Card>
    <label className="font-semibold">Import into <select value={kind} onChange={e => setKind(e.target.value)} className="ml-2 h-10 rounded-ctl border border-line bg-card px-2"><option>resources</option><option>skills</option><option>subjects</option></select></label>
    <label className="block mt-4 border-2 border-dashed border-line rounded-card p-8 text-center cursor-pointer">Choose a CSV file<input type="file" accept=".csv" onChange={upload} className="sr-only" /></label>
    {err && <p role="alert" className="mt-3 text-danger">{err}</p>}
    {res && <div className="mt-4 text-sm"><p className="text-ok font-semibold">{res.added} rows added.</p>
      {res.errors.map(e => <p key={e.row} className="text-danger">Row <span className="font-mono">{e.row}</span>: {e.error}</p>)}</div>}</Card></>
}
