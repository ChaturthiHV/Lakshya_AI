// Round initial badge for the signed-in user.
export default function Avatar({ name, email, className = 'h-8 w-8 text-[13px]' }) {
  const initial = (name || email || '?').trim().charAt(0).toUpperCase()
  return (
    <span
      className={`grid shrink-0 place-items-center rounded-full bg-white font-bold text-lk-btn ring-2 ring-white/40 ${className}`}
      aria-hidden="true"
    >
      {initial}
    </span>
  )
}
