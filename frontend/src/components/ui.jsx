import { Check, AlertTriangle, AlertOctagon, Info, Lock } from 'lucide-react'
const focus = 'focus-visible:outline focus-visible:outline-[3px] focus-visible:outline-[#7C9BFF] focus-visible:outline-offset-2'
export const Button = ({ variant = 'primary', className = '', ...p }) => {
  const v = { primary: 'bg-primary text-white', cta: 'bg-gradient-to-r from-gold to-[#FFCF4D] text-navy shadow-gold', secondary: 'bg-card text-primary border border-primary', ghost: 'text-primary' }[variant]
  return <button className={`min-h-[44px] px-4 rounded-ctl font-semibold text-sm transition hover:-translate-y-0.5 active:scale-[.98] ${focus} ${v} ${className}`} {...p} />
}
export const Card = ({ className = '', ...p }) => <section className={`isolate bg-card border border-line rounded-card shadow-card p-4 lg:p-6 ${className}`} {...p} />
const STATUS = { 'On track': ['bg-ok-bg text-ok', Check], 'At risk': ['bg-warn-bg text-warn', AlertTriangle], Critical: ['bg-danger-bg text-danger', AlertOctagon], Moved: ['bg-info-bg text-info', Info], Done: ['bg-ok-bg text-ok', Check] }
export const Badge = ({ label }) => { const [c, I] = STATUS[label]; return <span className={`inline-flex items-center gap-1.5 h-6 px-2.5 rounded-full text-xs font-semibold ${c}`}><I size={14} />{label}</span> }
export function ProgressRing({ value, size = 96, label, danger }) {
  const r = size / 2 - 8, c = 2 * Math.PI * r
  return <svg width={size} height={size} role="img" aria-label={label}>
    <defs><linearGradient id="rg"><stop offset="0" stopColor="#2554E8" /><stop offset="1" stopColor="#7C9BFF" /></linearGradient></defs>
    <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth="8" stroke="var(--surface)" />
    <circle cx={size / 2} cy={size / 2} r={r} fill="none" strokeWidth="8" strokeLinecap="round" stroke={danger ? 'var(--danger)' : 'url(#rg)'} strokeDasharray={c} strokeDashoffset={c * (1 - value / 100)} transform={`rotate(-90 ${size / 2} ${size / 2})`} style={{ transition: 'stroke-dashoffset .8s ease-out' }} />
    <text x="50%" y="54%" textAnchor="middle" className="font-mono fill-current" fontSize="18">{label}</text></svg>
}
const TYPE = { academic: 'border-[#2554E8] bg-primary-tint', career: 'border-career bg-career-tint', exam: 'border-gold bg-gold-tint' }
export const TaskCard = ({ t, onOpen }) => <button onClick={() => onOpen(t)} className={`w-full flex items-center gap-3 text-left border-l-4 rounded-ctl px-4 py-3 mb-2 ${TYPE[t.type]} ${focus}`}>
  <span className="flex-1"><b className={`font-semibold ${t.status === 'done' ? 'line-through opacity-70' : ''}`}>{t.title}</b><span className="block text-sm text-ink-soft capitalize">{t.type}</span></span>
  <span className="font-mono text-sm text-ink-soft">{t.rem}h</span>{t.status === 'done' ? <Badge label="Done" /> : t.missed ? <Badge label="Moved" /> : null}</button>
export function Drawer({ task, onClose, onStatus }) {
  if (!task) return null
  return <><div className="fixed inset-0 bg-navy/40 z-20" onClick={onClose} />
    <aside role="dialog" aria-modal="true" aria-label={task.title} className="fixed z-30 bg-card border border-line shadow-lift inset-x-0 bottom-0 rounded-t-hero p-6 lg:inset-y-0 lg:left-auto lg:right-0 lg:w-[420px] lg:rounded-none">
      <div className="flex justify-between items-start gap-2"><h3 className="text-xl">{task.title}</h3><Button variant="ghost" onClick={onClose}>Close</Button></div>
      <h3 className="text-base mt-4">Why this task?</h3><p className="text-sm text-ink-soft">{task.why}</p>
      <div className="grid grid-cols-3 gap-2 mt-6"><Button onClick={() => onStatus(task.id, 'done')}>Done</Button><Button variant="secondary" onClick={() => onStatus(task.id, 'partly')}>Partly done</Button><Button variant="secondary" onClick={() => onStatus(task.id, 'missed')}>Missed</Button></div></aside></>
}
export { Lock }
