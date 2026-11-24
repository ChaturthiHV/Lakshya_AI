import { createContext, useContext, useMemo } from 'react'
import { Navigate, Outlet, useLocation } from 'react-router-dom'
import { getProfile } from '../../api/student/profile'
import useAsync from '../../hooks/useAsync'
import useAuth from '../../hooks/useAuth'
import Alert from '../ui/Alert'
import Spinner from '../ui/Spinner'

const GateContext = createContext({ reload: () => {} })
export const useSetupGate = () => useContext(GateContext)

export const isProfileComplete = (p) => Boolean(p && p.branch && p.semester && p.career_goal_id && p.weekly_hours)

// Sits between login and the app. Until the student has given branch, semester, career goal and weekly
// hours, every page sends them to /app/setup. After that, /app/setup sends them home, and the menu's
// Profile page is where they change these details later.
export default function SetupGate() {
  const { user } = useAuth()
  const { pathname } = useLocation()
  const profile = useAsync(getProfile, [])
  const value = useMemo(() => ({ reload: profile.reload }), [profile.reload])

  if (profile.loading && !profile.data) return <Spinner full label="Loading your profile…" />
  if (profile.error && !profile.data) return <Alert tone="error">{profile.error.message}</Alert>

  const complete = isProfileComplete(profile.data)
  const onSetup = pathname === '/app/setup'
  const adminPage = user?.role === 'admin' && pathname.startsWith('/app/admin')
  if (!complete && !onSetup && !adminPage) return <Navigate to="/app/setup" replace />
  if (complete && onSetup) return <Navigate to="/app" replace />

  return (
    <GateContext.Provider value={value}>
      <Outlet />
    </GateContext.Provider>
  )
}
