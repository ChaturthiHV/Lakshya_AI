import { Link } from 'react-router-dom'

export default function Logo({ light = false, compact = false, className = '' }) {
  return (
    <Link to="/" className={`flex items-center gap-2.5 ${className}`} aria-label="Lakshya home">
      <img
        src={light ? '/assets/logo-mark-light.png' : '/assets/logo-mark.png'}
        alt=""
        className={compact ? 'h-9 w-auto' : 'h-14 w-auto'}
      />
      <div className="leading-none">
        <div
          className={`font-extrabold tracking-tight ${compact ? 'text-xl' : 'text-[30px]'} ${
            light ? 'text-white' : 'text-navy'
          }`}
        >
          Lakshya
        </div>
        {!compact && (
          <div className="mt-1 text-[7.5px] font-medium leading-tight text-navy/80">
            Adaptive Platform for Academic Workloads
            <br />
            &amp; Career Roadmaps
          </div>
        )}
      </div>
    </Link>
  )
}
