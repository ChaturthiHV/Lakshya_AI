const BASE =
  'w-full rounded-xl border border-slate-200 bg-white px-4 py-2.5 text-[14px] text-ink outline-none transition focus:border-brand focus:ring-2 focus:ring-brand/20'

// as: 'input' | 'select' | 'textarea'
export default function Field({ label, id, hint, error, as: As = 'input', className = '', children, ...props }) {
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-[12px] font-medium text-ink">
        {label}
      </label>
      <As id={id} className={`${BASE} mt-1`} aria-invalid={Boolean(error)} {...props}>
        {children}
      </As>
      {hint && !error && <p className="mt-1 text-[11.5px] text-ink/55">{hint}</p>}
      {error && <p className="mt-1 text-[11.5px] text-red-600">{error}</p>}
    </div>
  )
}
