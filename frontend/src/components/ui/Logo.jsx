import { Link } from 'react-router-dom'

// Logo mark + "Lakshya AI" heading. `light` = white version for the blue header.
export default function Logo({ light = false, compact = false, className = '' }) {
  const src = light ? '/assets/logo-icon-light.png' : '/assets/logo-icon.png'
  return (
    <Link to="/" className={`flex items-center gap-2.5 ${className}`} aria-label="Lakshya AI home">
      <img src={src} alt="" className={compact ? 'h-9 w-auto' : 'h-11 w-auto'} />
      <span
        className={`font-serif font-bold leading-none tracking-tight ${light ? 'text-white' : 'text-lk-navy'} ${
          compact ? 'text-[21px]' : 'text-[25px]'
        }`}
      >
        Lakshya <span className={light ? 'text-[#A9BBEA]' : 'text-lk-blue'}>AI</span>
      </span>
    </Link>
  )
}
