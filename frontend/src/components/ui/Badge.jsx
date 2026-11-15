const TONES = {
  green: 'bg-brand-100 text-brand-600',
  blue: 'bg-[#E3EEFD] text-[#2F6FDB]',
  amber: 'bg-[#FFF3D6] text-[#B7791F]',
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
