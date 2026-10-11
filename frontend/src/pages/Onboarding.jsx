import { useEffect, useState } from 'react'
import { get, post } from '../lib/api'
import { Button, Card } from '../components/ui'
const F = 'h-12 px-3 rounded-ctl border border-line bg-card w-full'
export default function Onboarding({ onDone }) {
  const [cat, setCat] = useState(null), [sem, setSem] = useState('3'), [sel, setSel] = useState({}), [skills, setSkills] = useState([]), [err, setErr] = useState('')
  useEffect(() => { get('/api/catalog').then(setCat) }, [])
  if (!cat) return <div className="h-40 rounded-card bg-surface animate-pulse" />
  const toggle = c => setSel(p => { const n = { ...p }; n[c] ? delete n[c] : n[c] = { difficulty: 2, exam_date: '', attended: '', total: '' }; return n })
  const set = (c, k, v) => setSel(p => ({ ...p, [c]: { ...p[c], [k]: v } }))
  async function save() {
    const codes = Object.keys(sel)
    if (!codes.length) return setErr('Pick at least one subject.')
    if (codes.some(c => !sel[c].exam_date)) return setErr('Add an exam date for every subject you picked.')
    try { setErr(''); await post('/api/onboarding', { skills, subjects: codes.map(c => ({ code: c, difficulty: +sel[c].difficulty, exam_date: sel[c].exam_date, attended: +sel[c].attended || 0, total: +sel[c].total || 0 })) }); onDone() }
    catch (e) { setErr('Could not save. Check the dates and try again.') }
  }
  const chip = on => `min-h-[44px] px-4 rounded-full border text-sm font-semibold ${on ? 'bg-primary-tint border-primary text-primary' : 'bg-surface border-line'}`
  return <Card className="max-w-2xl mx-auto"><h1 className="text-3xl mb-1">Set up your plan</h1><p className="text-ink-soft mb-4">Subjects follow the VTU CSE 2022 scheme. Everything you enter stays on your account.</p>
    <h3 className="text-lg mb-2">Semester</h3><div className="flex gap-2 mb-4">{['3', '4'].map(s => <button key={s} className={chip(s === sem)} onClick={() => setSem(s)}>Semester {s}</button>)}</div>
    <h3 className="text-lg mb-2">Your subjects</h3><div className="flex flex-wrap gap-2 mb-4">{cat.subjects.filter(s => s.semester === sem).map(s => <button key={s.code} aria-pressed={!!sel[s.code]} className={chip(!!sel[s.code])} onClick={() => toggle(s.code)}>{sel[s.code] && '✓ '}{s.code} {s.name}</button>)}</div>
    {Object.entries(sel).map(([c, v]) => <fieldset key={c} className="border border-line rounded-card p-4 mb-3"><legend className="font-semibold px-1">{c}</legend><div className="grid sm:grid-cols-2 gap-3">
      <label className="text-sm">Difficulty<select className={F} value={v.difficulty} onChange={e => set(c, 'difficulty', e.target.value)}><option value="1">Easy</option><option value="2">Medium</option><option value="3">Hard</option></select></label>
      <label className="text-sm">Exam date<input type="date" className={F} value={v.exam_date} onChange={e => set(c, 'exam_date', e.target.value)} /></label>
      <label className="text-sm">Classes attended<input type="number" min="0" className={F} value={v.attended} onChange={e => set(c, 'attended', e.target.value)} /></label>
      <label className="text-sm">Classes held<input type="number" min="0" className={F} value={v.total} onChange={e => set(c, 'total', e.target.value)} /></label></div></fieldset>)}
    <h3 className="text-lg mt-4 mb-2">Skills you want to build</h3><div className="flex flex-wrap gap-2 mb-4">{cat.skills.map(k => <button key={k} aria-pressed={skills.includes(k)} className={chip(skills.includes(k))} onClick={() => setSkills(p => p.includes(k) ? p.filter(x => x !== k) : [...p, k])}>{k}</button>)}</div>
    {err && <p role="alert" className="text-danger mb-3">{err}</p>}<Button variant="cta" onClick={save}>Build my plan</Button></Card>
}
