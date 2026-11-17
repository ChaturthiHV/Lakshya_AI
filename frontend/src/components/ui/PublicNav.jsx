import { useState } from 'react'
import Icon from './Icons'
import Logo from './Logo'
import { AuthActions, LINKS, NavLinks } from './PublicLinks'
import { Link, useLocation } from 'react-router-dom'

export default function PublicNav() {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  const isActive = (l) => loc.pathname === l.to && loc.hash === l.hash

  return (
    <header className="fixed inset-x-0 top-0 z-50 border-b border-lk-btn/10 bg-white/90 font-ui backdrop-blur">
      <div className="mx-auto flex h-16 max-w-[1560px] items-center justify-between gap-4 px-5 md:px-8 lg:px-12">
        <div className="flex items-center gap-4">
          <button
            className="text-lk-navy md:hidden"
            aria-label="Toggle menu"
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            <Icon name="menu" className="h-6 w-6" strokeWidth={2.2} />
          </button>
          <Logo />
        </div>

        <NavLinks className="hidden items-center gap-10 text-[14px] md:flex" linkClass="py-5" />

        <AuthActions />
      </div>

      {open && (
        <nav className="border-t border-lk-btn/10 bg-white px-5 py-3 md:hidden" aria-label="Mobile">
          {LINKS.map((l) => (
            <Link
              key={l.label}
              to={{ pathname: l.to, hash: l.hash }}
              onClick={() => setOpen(false)}
              className={`block rounded-lg px-3 py-2.5 text-sm font-medium ${isActive(l) ? 'bg-lk-sky text-lk-btn' : 'text-lk-navy'}`}
            >
              {l.label}
            </Link>
          ))}
        </nav>
      )}
    </header>
  )
}
