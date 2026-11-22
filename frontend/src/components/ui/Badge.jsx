const TONES = {
  green: 'bg-emerald-50 text-emerald-700',
  blue: 'bg-brand-100 text-lk-btn',
  amber: 'bg-amber-50 text-amber-700',
  red: 'bg-red-50 text-red-600',
  slate: 'bg-slate-100 text-slate-600',
  navy: 'bg-navy text-white',
}

export default function Badge({ tone = 'slate', children, className = '' }) {
  return (
    <span
      className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold ${TONES[tone] || TONES.slate} ${className}`}
    >
      {children}
    </span>
  )
}
