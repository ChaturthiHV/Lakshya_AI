const TONES = {
  info: 'bg-[#E3EEFD] text-[#1E4FA8]',
  success: 'bg-brand-50 text-brand-600',
  warning: 'bg-[#FFF3D6] text-[#8A5A12]',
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
