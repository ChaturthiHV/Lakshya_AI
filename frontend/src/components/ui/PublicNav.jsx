import { useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import useAuth from '../../hooks/useAuth'
import Icon from './Icons'
import Logo from './Logo'
import { AuthActions, LINKS, NavLinks } from './PublicLinks'

// Blue header bar, fixed to the top of the screen.
export default function PublicNav() {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  const { user } = useAuth()
  const isActive = (l) => loc.pathname === l.to && loc.hash === l.hash
  const item = 'block rounded-lg px-3 py-2.5 text-sm font-medium'

  return (
    <header className="fixed inset-x-0 top-0 z-50 bg-gradient-to-r from-lk-deep to-lk-btn font-ui text-white shadow-[0_4px_18px_-8px_rgba(17,27,63,0.45)]">
      <div className="mx-auto flex h-16 max-w-[1560px] items-center justify-between gap-4 px-5 md:px-8 lg:px-12">
        <div className="flex items-center gap-4">
          <button
            className="rounded-md p-1 text-white transition hover:bg-white/10"
            aria-label="Toggle menu"
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            <Icon name="menu" className="h-6 w-6" strokeWidth={2.2} />
          </button>
          <Logo light />
        </div>

        <NavLinks dark className="hidden items-center gap-10 text-[14px] md:flex" linkClass="py-5" />

        <AuthActions dark />
      </div>

      {open && (
        <>
          {/* tap anywhere outside to close the menu */}
          <div className="fixed inset-0 -z-10" onClick={() => setOpen(false)} aria-hidden="true" />
          <nav className="border-t border-white/15 bg-lk-btn px-5 py-3" aria-label="Mobile">
            {LINKS.map((l) => (
              <Link
                key={l.label}
                to={{ pathname: l.to, hash: l.hash }}
                onClick={() => setOpen(false)}
                className={`${item} ${isActive(l) ? 'bg-white/15 text-white' : 'text-white/85'}`}
              >
                {l.label}
              </Link>
            ))}
            {!user && (
              <Link to="/login" onClick={() => setOpen(false)} className={`${item} text-white/85`}>
                Log In
              </Link>
            )}
          </nav>
        </>
      )}
    </header>
  )
}
