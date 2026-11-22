import { useState } from 'react'

const BASE =
  'w-full rounded-xl border border-brand-100 bg-brand-50/40 px-4 py-3 text-[14px] text-ink outline-none transition focus:border-lk-blue focus:ring-2 focus:ring-lk-blue/20 aria-[invalid=true]:border-red-400'

// as: 'input' | 'select' | 'textarea'. type="password" gets a show/hide toggle.
export default function Field({
  label,
  id,
  hint,
  error,
  as: As = 'input',
  className = '',
  children,
  ...props
}) {
  const [shown, setShown] = useState(false)
  const isPassword = props.type === 'password'
  const input = (
    <As
      id={id}
      className={`${BASE} mt-1 ${isPassword ? 'pr-16' : ''}`}
      aria-invalid={Boolean(error)}
      {...props}
      type={isPassword && shown ? 'text' : props.type}
    >
      {children}
    </As>
  )
  return (
    <div className={className}>
      <label htmlFor={id} className="block text-[12.5px] font-semibold text-ink">
        {label}
      </label>
      {isPassword ? (
        <div className="relative">
          {input}
          <button
            type="button"
            onClick={() => setShown((s) => !s)}
            aria-pressed={shown}
            className="absolute right-3 top-1/2 mt-0.5 -translate-y-1/2 text-[12px] font-semibold text-lk-btn hover:underline"
          >
            {shown ? 'Hide' : 'Show'}
          </button>
        </div>
      ) : (
        input
      )}
      {hint && !error && <p className="mt-1 text-[11.5px] text-ink/55">{hint}</p>}
      {error && <p className="mt-1 text-[11.5px] text-red-600">{error}</p>}
    </div>
  )
}
