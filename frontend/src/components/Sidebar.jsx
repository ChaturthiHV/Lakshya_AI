import { useState } from 'react'
import { NavLink } from 'react-router-dom'
import lockup from '../assets/logo-lockup.png'
import mark from '../assets/logo-mark.png'
import './sidebar.css'

// Stroke icons (24x24). One path string per icon keeps the file small and needs no icon package.
const ICONS = {
  home: 'M3 11l9-8 9 8M5 10v10h14V10',
  study: 'M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2V5zM4 19a2 2 0 0 0 2 2h13',
  day: 'M9 6h11M9 12h11M9 18h11M4 6l1 1 2-2M4 12l1 1 2-2M4 18l1 1 2-2',
  calendar: 'M4 6h16v14H4zM4 10h16M8 3v4M16 3v4',
  skills: 'M4 20V10M10 20V4M16 20v-8M22 20H2',
  courses: 'M2 9l10-5 10 5-10 5-10-5zM6 11v5c0 1.5 3 3 6 3s6-1.5 6-3v-5',
  projects: 'M8 8l-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14',
  jobs: 'M3 8h18v12H3zM9 8V5h6v3M3 13h18',
  grid: 'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z',
  file: 'M6 3h9l4 4v14H6zM14 3v5h5',
  users: 'M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 20c0-3 3-5 6-5s6 2 6 5M17 11a2.5 2.5 0 1 0 0-5M21 19c0-2-1.5-3.5-4-4',
  target: 'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18zM12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z',
  inbox: 'M3 13l3-8h12l3 8v6H3zM3 13h5l1 3h6l1-3h5',
  user: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM4 21c0-4 4-6 8-6s8 2 8 6',
  logout: 'M9 4H5v16h4M16 8l4 4-4 4M20 12H9',
  chevron: 'M15 6l-6 6 6 6',
}

function Ico({ name, spin }) {
  return (
    <svg className={`lk-ico${spin ? ' lk-spin' : ''}`} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <path d={ICONS[name] || ICONS.grid} />
    </svg>
  )
}

const STUDENT = [
  { items: [['/', 'Home', 'home']] },
  { label: 'Plan', items: [['/study', 'Study', 'study'], ['/day', 'Daily plan', 'day'], ['/calendar', 'Calendar', 'calendar']] },
  { label: 'Grow', items: [['/skills', 'Skills & gap', 'skills'], ['/courses', 'Courses', 'courses'], ['/projects', 'Projects', 'projects'], ['/jobs', 'Job opportunities', 'jobs']] },
]
const ADMIN = [
  { items: [['/admin', 'Overview', 'grid']] },
  { label: 'Manage', items: [['/admin/data', 'Content', 'file'], ['/admin/students', 'Students', 'users'], ['/admin/career', 'Career & calendar', 'target'], ['/admin/reports', 'Reports inbox', 'inbox']] },
]
const ONBOARDING = [{ items: [['/onboarding', 'Complete profile', 'user']] }]

export function Sidebar({ user, isAdmin, needsOnboarding, onLogout }) {
  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem('lk-side-collapsed') === '1' } catch { return false }
  })
  const toggle = () => {
    setCollapsed((c) => {
      try { localStorage.setItem('lk-side-collapsed', c ? '0' : '1') } catch { /* storage blocked: ignore */ }
      return !c
    })
  }
  const [spin, setSpin] = useState({ to: '', n: 0 }) // the clicked item's icon turns one full round
  const groups = needsOnboarding ? ONBOARDING : isAdmin ? ADMIN : STUDENT

  return (
    <aside className={`lk-side${collapsed ? ' is-collapsed' : ''}`}>
      <NavLink to={isAdmin ? '/admin' : '/'} className="lk-brand" aria-label="Lakshya home">
        <img className="lk-logo-full" src={lockup} alt="Lakshya" />
        <img className="lk-logo-mark" src={mark} alt="Lakshya" />
      </NavLink>

      <nav className="lk-nav" aria-label="Main">
        {groups.map((g, gi) => (
          <div className="lk-group" key={gi}>
            {g.label && <div className="lk-group-label">{g.label}</div>}
            {g.items.map(([to, label, icon]) => (
              <NavLink key={to} to={to} end title={collapsed ? label : undefined} onClick={() => setSpin((s) => ({ to, n: s.n + 1 }))} className={({ isActive }) => `lk-link${isActive ? ' lk-active' : ''}`}>
                <Ico key={spin.to === to ? spin.n : 0} name={icon} spin={spin.to === to} />
                <span className="lk-label">{label}</span>
              </NavLink>
            ))}
          </div>
        ))}
        <button type="button" className="lk-link lk-collapse" onClick={toggle} title={collapsed ? 'Expand menu' : undefined}>
          <svg className="lk-ico" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
            <path d={ICONS.chevron} />
          </svg>
          <span className="lk-label">{collapsed ? 'Expand menu' : 'Collapse menu'}</span>
        </button>
      </nav>

      <div className="lk-foot">
        <NavLink to="/profile" end title={collapsed ? 'Profile' : undefined} onClick={() => setSpin((s) => ({ to: '/profile', n: s.n + 1 }))} className={({ isActive }) => `lk-user${isActive ? ' lk-active' : ''}`}>
          <Ico key={spin.to === '/profile' ? spin.n : 0} name="user" spin={spin.to === '/profile'} />
          <span className="lk-user-text">
            <b>{user?.name}</b>
            <span>{String(user?.role || '').replace('_', ' ')}</span>
          </span>
        </NavLink>
        <button type="button" className="lk-logout" onClick={onLogout} aria-label="Log out" title="Log out">
          <Ico name="logout" />
        </button>
        <div className="lk-tz">All times in IST</div>
      </div>
    </aside>
  )
}
