import { useState, useEffect } from 'react'
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api } from './api'
import { useApp } from './context/AppContext'
import { Modal } from './ui'
import { AuthModal } from './pages/AuthModal'
import { AuthPage } from './pages/AuthPage'
import { HomePage } from './pages/HomePage'
import { StudyPage } from './pages/StudyPage'
import { SkillsPage } from './pages/SkillsPage'
import { JobsPage } from './pages/JobsPage'
import { CalendarPage } from './pages/CalendarPage'
import { DayPlanPage } from './pages/DayPlanPage'
import { OnboardingPage } from './pages/OnboardingPage'
import { HistoryPage } from './pages/HistoryPage'
import { AdminStudentsPage } from './pages/AdminManage'
import { AdminCareerPage, AdminContentPage, AdminOverviewPage, AdminReportsPage } from './pages/AdminPages'

const NAV = {
  student: [
    ['/', 'Home'],
    ['/study', 'Study'],
    ['/skills', 'Skills & gap'],
    ['/jobs', 'Opportunities'],
    ['/history', 'AI & Quiz History'],
    ['/calendar', 'Calendar'],
    ['/day', 'Daily plan'],
  ],
  admin: [
    ['/admin', 'Overview'],
    ['/admin/data', 'Content'],
    ['/admin/students', 'Students'],
    ['/admin/career', 'Career & calendar'],
    ['/admin/reports', 'Reports inbox'],
  ],
}

const TITLES = {
  '/': 'Your Academic & Career Balance',
  '/onboarding': 'Complete Your Profile',
  '/study': 'Study',
  '/skills': 'Skills & gap',
  '/jobs': 'Opportunities',
  '/history': 'AI & Quiz History',
  '/calendar': 'Academic & Career Calendar',
  '/day': 'Daily Plan (IST)',
  '/admin': 'Admin overview',
  '/admin/data': 'Subjects, notes & papers',
  '/admin/students': 'Students, branches & semesters',
  '/admin/career': 'Drives, goals, courses & calendar',
  '/admin/reports': 'Reports inbox',
}

export default function App() {
  const { user, loading, theme, setTheme, toggleAI, logout, toastMsg, toast } = useApp()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const isAdminRoute = pathname.startsWith('/admin')
  const roleTab = isAdminRoute ? 'admin' : 'student'

  const [authOpen, setAuthOpen] = useState(false)
  const [alertsOpen, setAlertsOpen] = useState(false)
  const [notices, setNotices] = useState([])
  const [searchQ, setSearchQ] = useState('')
  const [searchRes, setSearchRes] = useState(null)
  const [copOpen, setCopOpen] = useState(false)
  const [copMsgs, setCopMsgs] = useState([{ who: 'ai', text: 'Ask me what to study today. I answer from your saved plan (pseudonym ID only).' }])
  const [copInput, setCopInput] = useState('')

  useEffect(() => {
    if (!user) return
    api('/api/student/planning/dashboard')
      .then((d) => setNotices(d.notices || []))
      .catch(() => {})
  }, [user, pathname])

  useEffect(() => {
    if (!user) return
    api('/api/student/planning/copilot/history?limit=15')
      .then((rows) => {
        if (Array.isArray(rows) && rows.length) {
          const hist = [{ who: 'ai', text: 'Ask me what to study today. I answer from your saved plan (pseudonym ID only).' }]
          rows.forEach((r) => {
            hist.push({ who: 'u', text: r.question })
            hist.push({ who: 'ai', text: r.answer })
          })
          setCopMsgs(hist)
        }
      })
      .catch(() => {})
  }, [user])

  const runSearch = async (e) => {
    e.preventDefault()
    if (!searchQ.trim() || !user) return
    const res = await api(`/api/student/academic/search?q=${encodeURIComponent(searchQ)}`)
    setSearchRes(res)
  }

  const askCopilot = async (qText) => {
    const q = (qText || copInput).trim()
    if (!q) return
    if (!user) {
      toast('Sign in first to ask Copilot about your saved plan.')
      setAuthOpen(true)
      return
    }
    setCopMsgs((m) => [...m, { who: 'u', text: q }])
    setCopInput('')
    try {
      const res = await api('/api/student/planning/copilot', { method: 'POST', body: { question: q } })
      setCopMsgs((m) => [...m, { who: 'ai', text: res.answer, label: res.label }])
    } catch (err) {
      setCopMsgs((m) => [...m, { who: 'ai', text: err.message }])
    }
  }

  const tickerItems = [
    ['IST', '7-layer deterministic timetable'],
    ['Privacy', 'Pseudonym ID only sent to Gemini'],
    ['Balance', 'Exam-aware & drive-aware priority'],
    ['Admin', 'Draft → Review → Published'],
    ['Free Stack', 'React + FastAPI + Neon + Gemini'],
  ]

  if (loading) return <div className="p-6 mut">Loading...</div>
  if (!user) return <AuthPage />

  const isAdminUser = ['college_admin', 'super_admin'].includes(user.role)
  const needsOnboarding = !isAdminUser && Boolean(user.profile && !user.profile.profile_completed)
  if (isAdminUser && !isAdminRoute) return <Navigate to="/admin" replace />
  if (!isAdminUser && isAdminRoute) return <Navigate to={needsOnboarding ? '/onboarding' : '/'} replace />
  if (needsOnboarding && pathname !== '/onboarding') return <Navigate to="/onboarding" replace />
  const navItems = needsOnboarding ? [['/onboarding', 'Complete profile']] : NAV[roleTab]

  return (
    <div className="app">
      <aside>
        <div className="logo">
          <i />
          Lakshya AI
        </div>

        <div className="side-role">
          <span className={`chip ${isAdminUser ? 'car' : 'ok'}`} style={{ transform: 'none' }}>
            {isAdminUser ? 'Admin dashboard' : 'Student dashboard'}
          </span>
        </div>

        <nav>
          {navItems.map(([to, lbl]) => (
            <NavLink key={to} to={to} end>
              {lbl}
            </NavLink>
          ))}
          <div className="nav-sep" />
          <button type="button" className="nav-btn" onClick={() => setAuthOpen(true)}>
            Profile
          </button>
          <button type="button" className="nav-btn logout" onClick={logout}>
            Logout
          </button>
        </nav>

        <div className="side-foot">
          All times in IST · AI can be switched off anytime
          {user && (
            <div className="mt-1 font-semibold">
              Signed in: {user.name} ({user.role})
            </div>
          )}
        </div>
      </aside>

      <main>
        <div className="tick">
          <div className="tick-inner">
            {[...tickerItems, ...tickerItems].map(([a, b], i) => (
              <span key={i}>
                <b>{a}</b> {b}
              </span>
            ))}
          </div>
        </div>

        <div className="top">
          <h1>
            {pathname === '/' && user ? `Hi ${user.name.split(' ')[0]}, your balanced plan` : TITLES[pathname] || 'Lakshya AI'}
          </h1>

          <form onSubmit={runSearch}>
            <input
              className="search"
              type="text"
              placeholder="Search subjects, notes, questions"
              value={searchQ}
              onChange={(e) => setSearchQ(e.target.value)}
            />
          </form>

          {user?.profile && (
            <button type="button" className="pill" onClick={toggleAI}>
              {user.profile.ai_enabled ? 'AI on' : 'AI off'}
            </button>
          )}

          <button type="button" className="pill" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? 'Light' : 'Dark'}
          </button>

          <button type="button" className="pill" onClick={() => setAlertsOpen(true)}>
            Alerts <b>{notices.length}</b>
          </button>

          <button type="button" className="pill" onClick={() => setAuthOpen(true)}>
            Profile / Account
          </button>
        </div>

        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/study" element={<StudyPage />} />
          <Route path="/skills" element={<SkillsPage />} />
          <Route path="/jobs" element={<JobsPage />} />
          <Route path="/history" element={<HistoryPage />} />
          <Route path="/calendar" element={<CalendarPage />} />
          <Route path="/day" element={<DayPlanPage />} />
          <Route path="/admin" element={<AdminOverviewPage />} />
          <Route path="/admin/data" element={<AdminContentPage />} />
          <Route path="/admin/students" element={<AdminStudentsPage />} />
          <Route path="/admin/career" element={<AdminCareerPage />} />
          <Route path="/admin/reports" element={<AdminReportsPage />} />
        </Routes>
      </main>

      <nav className="mnav">
        {navItems.map(([to, lbl]) => (
          <NavLink key={to} to={to} end>
            {lbl}
          </NavLink>
        ))}
        <button type="button" onClick={() => setAuthOpen(true)}>
          Profile
        </button>
        <button type="button" onClick={logout}>
          Logout
        </button>
      </nav>

      <div id="cop">
        {copOpen && (
          <div id="cp" className="card">
            <h3>Copilot</h3>
            <div className="max-h-60 overflow-auto mb-2">
              {copMsgs.map((m, i) => (
                <div key={i} className={`msg ${m.who === 'u' ? 'u' : ''}`}>
                  <div>{m.text}</div>
                  {m.label && <small className="mut block mt-1">{m.label}</small>}
                </div>
              ))}
            </div>
            <div className="flex flex-wrap gap-1 mb-2">
              <button type="button" className="btn s g" onClick={() => askCopilot('Should I study DBMS or SQL today?')}>
                DBMS or SQL today?
              </button>
              <button type="button" className="btn s g" onClick={() => askCopilot('Which drive should I prepare for first?')}>
                Which drive first?
              </button>
            </div>
            <form
              className="flex gap-2"
              onSubmit={(e) => {
                e.preventDefault()
                askCopilot()
              }}
            >
              <input type="text" placeholder="Ask from your plan..." value={copInput} onChange={(e) => setCopInput(e.target.value)} />
              <button className="btn s">Send</button>
            </form>
          </div>
        )}
        <button type="button" aria-label="Open copilot" onClick={() => setCopOpen(!copOpen)}>
          ✦
        </button>
      </div>

      <Modal open={authOpen} onClose={() => setAuthOpen(false)} title={user ? 'Account, Consent & Profile' : 'Sign in to Lakshya AI'}>
        <AuthModal onClose={() => setAuthOpen(false)} />
      </Modal>

      <Modal open={alertsOpen} onClose={() => setAlertsOpen(false)} title="In-app Reminders & Notices">
        {!notices.length && <p className="mut text-sm">No notifications yet.</p>}
        {notices.map((n) => (
          <div key={n.id} className="task">
            <div className="flex-1">
              <b>{n.title}</b>
              <small className="mut block">{n.message}</small>
            </div>
          </div>
        ))}
      </Modal>

      <Modal open={!!searchRes} onClose={() => setSearchRes(null)} title={`Search results for "${searchQ}"`}>
        {searchRes && (
          <div className="grid gap-3 text-sm">
            <div>
              <b>Subjects ({searchRes.subjects.length})</b>
              {searchRes.subjects.map((s) => (
                <div key={s.id}>{s.code} — {s.name}</div>
              ))}
            </div>
            <div>
              <b>Notes ({searchRes.notes.length})</b>
              {searchRes.notes.map((n) => (
                <div key={n.id}>{n.title}</div>
              ))}
            </div>
            <div>
              <b>Past Questions ({searchRes.questions.length})</b>
              {searchRes.questions.map((q) => (
                <div key={q.id}>{q.text} [{q.marks}M]</div>
              ))}
            </div>
          </div>
        )}
      </Modal>

      {toastMsg && <div className="toast">{toastMsg}</div>}
    </div>
  )
}
