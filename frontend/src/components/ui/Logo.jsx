import { Link } from 'react-router-dom'

// Mortarboard mark + "Lakshya" wordmark, as in the design.
export default function Logo({ light = false, compact = false, className = '' }) {
  const colour = light ? 'text-white' : 'text-lk-navy'
  return (
    <Link to="/" className={`flex items-center gap-2 ${colour} ${className}`} aria-label="Lakshya home">
      <svg viewBox="0 0 48 32" className={compact ? 'h-6 w-auto' : 'h-8 w-auto'} aria-hidden="true">
        <path d="M24 2 2 11l22 9 22-9z" fill="currentColor" />
        <path d="M11 17v7c0 3 6 6 13 6s13-3 13-6v-7l-13 5z" fill="currentColor" />
        <path d="M44 12v12" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
      </svg>
      <span className={`font-serif font-bold tracking-tight ${compact ? 'text-xl' : 'text-[26px]'}`}>
        Lakshya
      </span>
    </Link>
  )
}
