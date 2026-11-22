import { Link, useLocation } from 'react-router-dom'
import useAuth from '../../hooks/useAuth'
import Avatar from './Avatar'
import Icon from './Icons'

// One source of truth so the header and the footer always show the same content.
export const LINKS = [
  { label: 'Home', to: '/', hash: '' },
  { label: 'Features', to: '/', hash: '#features' },
  { label: 'How It Works', to: '/', hash: '#how-it-works' },
  { label: 'For Students', to: '/', hash: '#students' },
]

export function NavLinks({ dark = false, onNavigate, className = '', linkClass = '' }) {
  const loc = useLocation()
  const isActive = (l) => loc.pathname === l.to && loc.hash === l.hash
  const idle = dark
    ? 'font-medium text-white/80 hover:text-white'
    : 'font-medium text-lk-navy/80 hover:text-lk-blue'
  const active = dark ? 'font-semibold text-white' : 'font-semibold text-lk-navy'
  const bar = dark ? 'bg-white' : 'bg-lk-btn'
  return (
    <nav className={className} aria-label="Site">
      {LINKS.map((l) => (
        <Link
          key={l.label}
          to={{ pathname: l.to, hash: l.hash }}
          onClick={onNavigate}
          className={`relative transition-colors ${isActive(l) ? active : idle} ${linkClass}`}
        >
          {l.label}
          {isActive(l) && <span className={`absolute inset-x-0 -bottom-1 h-[2px] rounded ${bar}`} />}
        </Link>
      ))}
    </nav>
  )
}

export function AuthActions({ dark = false }) {
  const { user, signOut } = useAuth()
  const primary = dark ? 'bg-white text-lk-navy hover:bg-lk-sky' : 'bg-lk-btn text-white hover:bg-lk-deep'
  const outline = dark
    ? 'border-white/60 text-white hover:bg-white/10'
    : 'border-lk-btn/70 text-lk-btn hover:bg-lk-sky'
  return (
    <div className="flex items-center gap-2 sm:gap-3">
      {user ? (
        <>
          <Link
            to="/app/profile"
            aria-label="Profile"
            className={`flex items-center gap-2 rounded-full border py-1 pl-1 pr-1 text-[13px] font-semibold transition sm:pr-4 ${outline}`}
          >
            <Avatar name={user.name} email={user.email} />
            <span className="hidden sm:block">Profile</span>
          </Link>
          <Link
            to="/app"
            className={`hidden items-center gap-2 rounded-full px-5 py-2 text-[13px] font-semibold shadow-soft transition md:flex ${primary}`}
          >
            Open app <Icon name="arrow" className="h-4 w-4" strokeWidth={2.2} />
          </Link>
          <button
            onClick={signOut}
            className={`rounded-full border px-4 py-1.5 text-[13px] font-semibold transition ${outline}`}
          >
            Log out
          </button>
        </>
      ) : (
        <>
          <Link
            to="/login"
            className={`hidden rounded-full border px-5 py-1.5 text-[13px] font-semibold transition sm:block ${outline}`}
          >
            Log In
          </Link>
          <Link
            to="/register"
            className={`flex items-center gap-2 rounded-full px-5 py-2 text-[13px] font-semibold shadow-soft transition ${primary}`}
          >
            Get Started <Icon name="arrow" className="h-4 w-4" strokeWidth={2.2} />
          </Link>
        </>
      )}
    </div>
  )
}
