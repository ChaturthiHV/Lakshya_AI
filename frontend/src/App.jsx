import { useState, useEffect } from 'react'
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import { api } from './api'
import { useApp } from './context/AppContext'
import { CleanText, Icon, Modal } from './ui'
import { ProfilePage } from './pages/ProfilePage'
import { AuthPage } from './pages/AuthPage'
import { HomePage } from './pages/HomePage'
import { StudyPage } from './pages/StudyPage'
import { SkillsPage } from './pages/SkillsPage'
import { JobsPage } from './pages/JobsPage'
import { CalendarPage } from './pages/CalendarPage'
import { DayPlanPage } from './pages/DayPlanPage'
import { AlarmManager } from './components/AlarmManager'
import { GlobalSearch } from './components/GlobalSearch'
import { Sidebar } from './components/Sidebar'
import { Splash } from './components/Splash'
import { OnboardingPage } from './pages/OnboardingPage'
import { AdminStudentsPage } from './pages/AdminManage'
import { AdminCareerPage, AdminContentPage, AdminOverviewPage, AdminReportsPage } from './pages/AdminPages'

const TITLES = {
  '/': 'Your Academic & Career Balance',
  '/onboarding': 'Complete Your Profile',
  '/profile': 'My Profile',
  '/study': 'Study',
  '/skills': 'Skills & gap',
  '/courses': 'Courses for your goal & skills',
  '/projects': 'Projects for your goal & skills',
  '/jobs': 'Job Opportunities',
  '/calendar': 'Academic & Career Calendar',
  '/day': 'Daily Plan (IST)',
  '/admin': 'Admin overview',
  '/admin/data': 'Subjects, notes & papers',
  '/admin/students': 'Students, branches & semesters',
  '/admin/career': 'Drives, skills & goals',
  '/admin/reports': 'Reports inbox',
}

function AppInner() {
  const { user, loading, theme, setTheme, logout, toastMsg, toast } = useApp()
  const { pathname } = useLocation()
  const navigate = useNavigate()
  const isProfileRoute = pathname === '/profile'
  const isAdminRoute = pathname.startsWith('/admin')

  const [alertsOpen, setAlertsOpen] = useState(false)
  const [notices, setNotices] = useState([])
  const [copOpen, setCopOpen] = useState(false)
  const [copMsgs, setCopMsgs] = useState([{ who: 'ai', text: 'Ask me what to study today. I answer from your saved plan (pseudonym ID only).' }])
  const [copInput, setCopInput] = useState('')

  const isAdminAccount = ['college_admin', 'super_admin'].includes(user?.role)

  useEffect(() => {
    if (!user) return
    if (isAdminAccount) {
      api('/api/admin/alerts')
        .then((d) => setNotices(d.alerts || []))
        .catch(() => { })
      return
    }
    api('/api/student/planning/notices')
      .then((d) => setNotices(d.notices || []))
      .catch(() => { })
  }, [user, pathname, isAdminAccount])

  const unreadNoticesCount = isAdminAccount
    ? notices.length
    : notices.filter((n) => !n.is_read).length

  const markAllStudentNoticesRead = async () => {
    try {
      await api('/api/student/planning/notices/read-all', { method: 'POST' })
      setNotices((prev) => prev.map((n) => ({ ...n, is_read: true })))
    } catch {
      /* ignore */
    }
  }

  useEffect(() => {
    if (!user || isAdminAccount) return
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
      .catch(() => { })
  }, [user, isAdminAccount])

  const askCopilot = async (qText) => {
    const q = (qText || copInput).trim()
    if (!q) return
    if (!user) {
      toast('Sign in first to ask Copilot about your saved plan.')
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

  if (loading) return <div className="p-6 mut">Loading...</div>
  if (!user) return <AuthPage />

  const isAdminUser = ['college_admin', 'super_admin'].includes(user.role)
  const needsOnboarding = !isAdminUser && Boolean(user.profile && !user.profile.profile_completed)
  if (isAdminUser && !isAdminRoute && !isProfileRoute) return <Navigate to="/admin" replace />
  if (!isAdminUser && isAdminRoute) return <Navigate to={needsOnboarding ? '/onboarding' : '/'} replace />
  if (needsOnboarding && pathname !== '/onboarding' && !isProfileRoute) return <Navigate to="/onboarding" replace />

  return (
    <div className="app">
      <Sidebar user={user} isAdmin={isAdminUser} needsOnboarding={needsOnboarding} onLogout={logout} />

      <main>
        <div className="top">
          <h1>
            {pathname === '/' && user ? `Hi ${user.name.split(' ')[0]}, your balanced plan` : TITLES[pathname] || 'Lakshya AI'}
          </h1>

          {!isAdminUser && !needsOnboarding && <GlobalSearch />}

          <button type="button" className="pill" onClick={() => setTheme(theme === 'dark' ? 'light' : 'dark')}>
            {theme === 'dark' ? 'Light' : 'Dark'}
          </button>

          <button type="button" className="pill" onClick={() => setAlertsOpen(true)}>
            Alerts <b>{unreadNoticesCount}</b>
          </button>

          <button type="button" className="pill" onClick={() => navigate('/profile')}>
            Profile
          </button>
        </div>

        {!isAdminUser && !needsOnboarding && <AlarmManager />}

        <Routes>
          <Route path="/" element={<HomePage />} />
          <Route path="/onboarding" element={<OnboardingPage />} />
          <Route path="/profile" element={<ProfilePage />} />
          <Route path="/study" element={<StudyPage />} />
          <Route path="/skills" element={<SkillsPage />} />
          <Route path="/courses" element={<JobsPage key="courses" mode="courses" />} />
          <Route path="/projects" element={<JobsPage key="projects" mode="projects" />} />
          <Route path="/internships" element={<Navigate to="/jobs" replace />} />
          <Route path="/jobs" element={<JobsPage key="jobs" mode="jobs" />} />
          <Route path="/calendar" element={<CalendarPage />} />
          <Route path="/day" element={<DayPlanPage />} />
          <Route path="/admin" element={<AdminOverviewPage />} />
          <Route path="/admin/data" element={<AdminContentPage />} />
          <Route path="/admin/students" element={<AdminStudentsPage />} />
          <Route path="/admin/career" element={<AdminCareerPage />} />
          <Route path="/admin/reports" element={<AdminReportsPage />} />
        </Routes>
      </main>

      <div id="cop">
        {copOpen && (
          <div id="cp" className="card">
            <h3>Copilot</h3>
            <div className="max-h-60 overflow-auto mb-2">
              {copMsgs.map((m, i) => (
                <div key={i} className={`msg ${m.who === 'u' ? 'u' : ''}`}>
                  <CleanText text={m.text} className="whitespace-pre-wrap text-sm" />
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
        <button
          type="button"
          aria-label="Open StudyDesk"
          title="Open StudyDesk"
          onClick={() => window.open('https://studydesksd.vercel.app', '_blank', 'noopener,noreferrer')}
        >
          <Icon name="sparkles" size={20} />
        </button>
      </div>

      <Modal
        open={alertsOpen}
        onClose={() => setAlertsOpen(false)}
        title={isAdminAccount ? 'Admin Action Alerts' : 'In-app Reminders & Notices'}
      >
        <div className="grid gap-2">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-1">
            <small className="mut">
              {isAdminAccount
                ? 'New skill and career goal requests from students, and open student reports. They clear once you accept or resolve them.'
                : 'Exam, test, submission and placement drive reminders, admin replies on your requests and reports, and schedule updates.'}
            </small>
            {!isAdminAccount && unreadNoticesCount > 0 && (
              <button type="button" className="btn s g" onClick={markAllStudentNoticesRead}>
                Mark all read
              </button>
            )}
          </div>
          {!notices.length && <p className="mut text-sm mb-0">No active alerts right now.</p>}
          {notices.map((n) => {
            const targetRoute = n.route || (n.kind === 'plan_moved' ? '/day' : n.kind === 'calendar' ? '/calendar' : '/day')
            return (
              <div key={n.id} className="task items-start">
                <div className="flex-1">
                  <div className="flex items-center gap-2 flex-wrap">
                    <b>{n.title}</b>
                    {n.severity && <span className={`chip ${n.severity === 'high' ? 'bad' : n.severity === 'medium' ? 'warn' : ''}`}>{n.severity}</span>}
                    {!isAdminAccount && n.is_read && <span className="chip">Read</span>}
                  </div>
                  <small className="mut block mt-0.5">{n.message}</small>
                </div>
                <button
                  type="button"
                  className="btn s g"
                  onClick={() => {
                    setAlertsOpen(false)
                    navigate(targetRoute)
                  }}
                >
                  Open &rarr;
                </button>
              </div>
            )
          })}
        </div>
      </Modal>

      {toastMsg && <div className="toast">{toastMsg}</div>}
    </div>
  )
}

export default function App() {
  return (
    <>
      <Splash />
      <AppInner />
    </>
  )
}
