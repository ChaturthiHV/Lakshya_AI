import { useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'
import useAuth from '../../hooks/useAuth'
import ConsentModal from '../student/ConsentModal'
import Button from './Button'
import Icon from './Icons'
import Logo from './Logo'

// Sidebar items come from every src/nav/*.nav.js file (nothing to register by hand).
const navFiles = import.meta.glob('../../nav/*.nav.js', { eager: true })
const ITEMS = Object.values(navFiles)
  .flatMap((m) => m.default)
  .sort((a, b) => a.order - b.order)

export default function Layout() {
  const { user, signOut } = useAuth()
  const [open, setOpen] = useState(false)
  const items = ITEMS.filter((i) => !i.adminOnly || user?.role === 'admin')
  const sections = [...new Set(items.map((i) => i.section))]

  return (
    <div className="flex min-h-screen bg-mist">
      <aside
        className={`fixed inset-y-0 left-0 z-40 w-64 overflow-y-auto border-r border-brand-100 bg-white p-4 transition-transform lg:static lg:translate-x-0 ${
          open ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <Logo compact />
        <nav aria-label="App" className="mt-6 space-y-5">
          {sections.map((s) => (
            <div key={s}>
              <p className="px-3 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-ink/45">{s}</p>
              <ul className="mt-1.5 space-y-0.5">
                {items
                  .filter((i) => i.section === s)
                  .map((i) => (
                    <li key={i.to}>
                      <NavLink
                        to={i.to}
                        end={i.to === '/app'}
                        onClick={() => setOpen(false)}
                        className={({ isActive }) =>
                          `flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition ${
                            isActive ? 'bg-brand-100 text-brand-600' : 'text-ink/80 hover:bg-brand-50'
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
      {open && <div className="fixed inset-0 z-30 bg-navy-900/30 lg:hidden" onClick={() => setOpen(false)} />}

      <div className="min-w-0 flex-1">
        <header className="sticky top-0 z-20 flex h-14 items-center justify-between border-b border-brand-100 bg-white/95 px-4 backdrop-blur md:px-8">
          <button className="text-navy lg:hidden" aria-label="Open menu" onClick={() => setOpen(true)}>
            <Icon name="menu" className="h-6 w-6" />
          </button>
          <div className="ml-auto flex items-center gap-3">
            <span className="hidden text-[12.5px] text-ink/70 sm:block">{user?.name || user?.email}</span>
            <Button variant="ghost" size="sm" onClick={signOut}>
              Log out
            </Button>
          </div>
        </header>
        <main className="mx-auto max-w-[1100px] px-4 py-6 md:px-8">
          <Outlet />
        </main>
      </div>

      {user && user.consent_answered === false && <ConsentModal />}
    </div>
  )
}
