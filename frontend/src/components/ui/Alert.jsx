const TONES = {
  info: 'bg-brand-50 text-lk-btn',
  success: 'bg-emerald-50 text-emerald-700',
  warning: 'bg-amber-50 text-amber-800',
  error: 'bg-red-50 text-red-700',
}

export default function Alert({ tone = 'info', children, className = '' }) {
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={`rounded-xl px-4 py-3 text-[13px] leading-relaxed ${TONES[tone]} ${className}`}
    >
      {children}
    </div>
  )
}
