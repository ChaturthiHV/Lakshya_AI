import PageHeader from '../components/PageHeader'
import { useState } from 'react'
import { addDays, format } from 'date-fns'
import { Info, Lock } from 'lucide-react'
import { Card, TaskCard } from '../components/ui'
export default function Roadmap({ data, onOpen, msg }) {
  const [day, setDay] = useState(0), list = data.tasks.filter(t => t.day === day)
  return <><PageHeader title="Roadmap" />
    {msg && <div role="status" className="bg-info-bg border border-info rounded-card p-4 mb-4">{msg}</div>}
    {data.tasks.some(t => t.type === 'exam' && t.status !== 'done') && <div className="bg-gold-tint border border-gold rounded-ctl p-3 mb-4 flex gap-2"><Info size={18} /><span><b>Exam week.</b> Exam prep comes first.</span></div>}
    <div role="tablist" className="flex gap-2 overflow-x-auto mb-4">{[0, 1, 2, 3, 4, 5, 6].map(i => <button key={i} role="tab" aria-selected={i === day} onClick={() => setDay(i)} className={`min-h-[44px] px-4 rounded-full border whitespace-nowrap font-semibold text-sm ${i === day ? 'bg-primary-tint border-primary text-primary' : 'bg-surface border-line'}`}>{format(addDays(new Date(), i), 'EEE d MMM')}</button>)}</div>
    <Card>{list.length ? list.map(t => <TaskCard key={t.id} t={t} onOpen={onOpen} />) : <p className="text-ink-soft">No tasks on this day.</p>}
      <div className="stripe-buffer border-l-4 border-[#8E9ABA] rounded-ctl px-4 py-3"><b>Buffer time</b><span className="block text-sm text-ink-soft">Left free on purpose</span></div></Card>
    <div className="mt-4 space-y-2">{data.tasks.filter(t => t.blocked).map(t => <div key={t.id} className="border border-dashed border-[#8E9ABA] rounded-ctl p-3 text-ink-soft flex gap-2"><Lock size={16} />{t.title} unlocks after its prerequisite is done.</div>)}</div></>
}
