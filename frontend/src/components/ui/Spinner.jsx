export default function Spinner({ label = 'Loading…', full = false }) {
  return (
    <div
      className={`flex items-center justify-center gap-3 text-[13px] text-ink/60 ${full ? 'min-h-[60vh]' : 'py-10'}`}
      role="status"
    >
      <svg className="h-5 w-5 animate-spin text-brand" viewBox="0 0 24 24" fill="none" aria-hidden="true">
        <circle cx="12" cy="12" r="9" stroke="currentColor" strokeWidth="3" opacity=".25" />
        <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
      </svg>
      {label}
    </div>
  )
}
