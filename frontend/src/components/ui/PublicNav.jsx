import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import useAuth from '../../hooks/useAuth'
import Icon from './Icons'
import Logo from './Logo'

const LINKS = [
  { label: 'Home', to: '/', hash: '' },
  { label: 'Features', to: '/', hash: '#features' },
  { label: 'How It Works', to: '/', hash: '#how-it-works' },
  { label: 'For Students', to: '/', hash: '#students' },
]

export default function PublicNav() {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  const { user } = useAuth()
  const isActive = (l) => loc.pathname === l.to && loc.hash === l.hash

  return (
    <header className="sticky top-0 z-50 bg-white/95 shadow-soft backdrop-blur">
      <div className="mx-auto flex h-[72px] max-w-[1240px] items-center justify-between gap-4 px-5 md:px-8">
        <div className="flex items-center gap-5">
          <button className="text-navy md:hidden" aria-label="Toggle menu" aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            <Icon name="menu" className="h-6 w-6" strokeWidth={2.2} />
          </button>
          <Logo />
        </div>

        <nav className="hidden items-center gap-8 md:flex" aria-label="Main">
          {LINKS.map((l) => (
            <Link
              key={l.label}
              to={{ pathname: l.to, hash: l.hash }}
              className={`relative py-6 text-[12.5px] font-medium transition-colors hover:text-brand ${isActive(l) ? 'text-brand' : 'text-ink'}`}
            >
              {l.label}
              {isActive(l) && <span className="absolute inset-x-0 bottom-3 h-[2px] rounded bg-brand" />}
            </Link>
          ))}
        </nav>

        <div className="flex items-center gap-4">
          {user ? (
            <Link
              to="/app"
              className="flex items-center gap-2 rounded-full bg-brand px-5 py-3 text-[12.5px] font-semibold text-white shadow-soft transition hover:bg-brand-600"
            >
              Open app <Icon name="arrow" className="h-4 w-4" strokeWidth={2.2} />
            </Link>
          ) : (
            <>
              <Link to="/login" className="hidden text-[12.5px] font-semibold text-navy hover:text-brand sm:block">
                Log in
              </Link>
              <Link
                to="/register"
                className="flex items-center gap-2 rounded-full bg-brand px-5 py-3 text-[12.5px] font-semibold text-white shadow-soft transition hover:bg-brand-600"
              >
                Get Started <Icon name="arrow" className="h-4 w-4" strokeWidth={2.2} />
              </Link>
            </>
          )}
        </div>
      </div>

      {open && (
        <nav className="border-t border-brand-100 bg-white px-5 py-3 md:hidden" aria-label="Mobile">
          {LINKS.map((l) => (
            <Link
              key={l.label}
              to={{ pathname: l.to, hash: l.hash }}
              onClick={() => setOpen(false)}
              className={`block rounded-lg px-3 py-2.5 text-sm font-medium ${isActive(l) ? 'bg-brand-50 text-brand' : 'text-ink'}`}
            >
              {l.label}
            </Link>
          ))}
        </nav>
      )}
    </header>
  )
}
