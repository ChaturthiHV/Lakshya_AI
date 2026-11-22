import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import useAuth from '../../hooks/useAuth'
import ConsentModal from '../student/ConsentModal'
import Avatar from './Avatar'
import Icon from './Icons'
import Logo from './Logo'
import PublicFooter from './PublicFooter'
import { Link } from 'react-router-dom'

// Sidebar items come from every src/nav/*.nav.js file (nothing to register by hand).
const navFiles = import.meta.glob('../../nav/*.nav.js', { eager: true })
const ITEMS = Object.values(navFiles)
  .flatMap((m) => m.default)
  .sort((a, b) => a.order - b.order)

const LogoutIcon = () => (
  <svg
    viewBox="0 0 24 24"
    className="h-4 w-4"
    fill="none"
    stroke="currentColor"
    strokeWidth="2"
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
  >
    <path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4" />
    <path d="m16 17 5-5-5-5M21 12H9" />
  </svg>
)

export default function Layout() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const { pathname } = useLocation()
  const items = ITEMS.filter((i) => !i.adminOnly || user?.role === 'admin')
  const sections = [...new Set(items.map((i) => i.section))]

  // The menu closes on any tap outside it, on Escape, and when the page changes.
  useEffect(() => setOpen(false), [pathname])
  useEffect(() => {
    const onKey = (e) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  return (
    <div className="min-h-screen bg-mist">
      {/* Blue header, fixed to the top */}
      <header className="fixed inset-x-0 top-0 z-50 flex h-16 items-center justify-between gap-3 bg-gradient-to-r from-lk-deep to-lk-btn px-3 text-white shadow-[0_4px_18px_-8px_rgba(17,27,63,0.45)] sm:px-6">
        <div className="flex min-w-0 items-center gap-2 sm:gap-4">
          <button
            className="rounded-lg p-1.5 text-white transition hover:bg-white/15"
            aria-label="Toggle menu"
            aria-expanded={open}
            onClick={() => setOpen((o) => !o)}
          >
            <Icon name="menu" className="h-6 w-6" strokeWidth={2.2} />
          </button>
          <Logo light compact />
        </div>
        <div className="flex items-center gap-2 sm:gap-3">
          <Link
            to="/app/profile"
            aria-label="Profile"
            className="flex items-center gap-2 rounded-full bg-white/10 py-1 pl-1 pr-1 transition hover:bg-white/15 sm:pr-4"
          >
            <Avatar name={user?.name} email={user?.email} className="h-8 w-8 text-[13px]" />
            <span className="hidden max-w-[140px] truncate text-[13px] font-semibold sm:block">
              {user?.name?.split(' ')[0] || 'Profile'}
            </span>
          </Link>
          <button
            onClick={signOut}
            aria-label="Log out"
            className="flex items-center gap-2 rounded-full border border-white/50 px-3 py-1.5 text-[13px] font-semibold text-white transition hover:bg-white hover:text-lk-btn sm:px-4"
          >
            <LogoutIcon />
            <span className="hidden sm:block">Log out</span>
          </button>
        </div>
      </header>

      {/* Tap outside the menu to close it */}
      {open && (
        <div
          className="fixed inset-0 z-30 bg-navy-900/40 backdrop-blur-[1px]"
          onClick={() => setOpen(false)}
          aria-hidden="true"
        />
      )}

      {/* Menu drawer, between the fixed header and footer */}
      <aside
        aria-hidden={!open}
        className={`fixed bottom-11 left-0 top-16 z-40 w-72 max-w-[85vw] overflow-y-auto bg-white p-4 transition-transform duration-300 ${
          open ? 'translate-x-0 shadow-2xl' : '-translate-x-full'
        }`}
      >
        <Link
          to="/app/profile"
          className="flex items-center gap-3 rounded-2xl bg-gradient-to-br from-lk-deep to-lk-btn p-3 text-white"
        >
          <Avatar name={user?.name} email={user?.email} className="h-10 w-10 text-[15px]" />
          <span className="min-w-0">
            <span className="block truncate text-[13.5px] font-semibold">{user?.name || 'Student'}</span>
            <span className="block truncate text-[11.5px] text-white/75">{user?.email}</span>
          </span>
        </Link>
        <nav aria-label="App" className="mt-5 space-y-5">
          {sections.map((s) => (
            <div key={s}>
              <p className="px-3 text-[10.5px] font-semibold uppercase tracking-[0.1em] text-lk-btn/50">
                {s}
              </p>
              <ul className="mt-1.5 space-y-1">
                {items
                  .filter((i) => i.section === s)
                  .map((i) => (
                    <li key={i.to}>
                      <NavLink
                        to={i.to}
                        end={i.to === '/app'}
                        onClick={() => setOpen(false)}
                        tabIndex={open ? 0 : -1}
                        className={({ isActive }) =>
                          `flex items-center gap-3 rounded-xl px-3 py-2.5 text-[13px] font-medium transition ${
                            isActive
                              ? 'bg-brand-100 font-semibold text-lk-btn'
                              : 'text-ink/80 hover:bg-brand-50 hover:text-lk-btn'
                          }`
                        }
                      >
                        <Icon name={i.icon} className="h-4 w-4" />
                        {i.label}
                      </NavLink>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </nav>
      </aside>

      <main className="mx-auto max-w-[1200px] px-4 pb-16 pt-24 motion-safe:animate-fade-up md:px-8">
        <Outlet />
      </main>

      {/* Blue footer, fixed to the bottom */}
      <PublicFooter />

      {user && user.consent_answered === false && <ConsentModal />}
    </div>
  )
}
