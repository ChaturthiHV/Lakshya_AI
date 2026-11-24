import { Suspense } from 'react'
import { Navigate, Outlet, Route, Routes } from 'react-router-dom'
import ProtectedRoute from '../components/student/ProtectedRoute'
import SetupGate from '../components/student/SetupGate'
import Layout from '../components/ui/Layout'
import PublicFooter from '../components/ui/PublicFooter'
import PublicNav from '../components/ui/PublicNav'
import Spinner from '../components/ui/Spinner'

// Every src/routes/*.routes.jsx is picked up here. Nothing to register by hand.
const files = import.meta.glob('./*.routes.jsx', { eager: true })
const all = Object.values(files).flatMap((m) => m.default)
const publicRoutes = all.filter((r) => r.public)
const adminRoutes = all.filter((r) => r.admin)
const setupRoutes = all.filter((r) => r.setup)
const appRoutes = all.filter((r) => !r.public && !r.admin && !r.setup)

function PublicLayout() {
  return (
    <div className="flex min-h-screen flex-col bg-white">
      <PublicNav />
      <div className="flex-1 pb-11 pt-16">
        <Outlet />
      </div>
      <PublicFooter />
    </div>
  )
}

const toRoute = (r) => <Route key={r.path} path={r.path} element={r.element} />

export default function AppRoutes() {
  return (
    <Suspense fallback={<Spinner full />}>
      <Routes>
        <Route element={<PublicLayout />}>{publicRoutes.map(toRoute)}</Route>
        <Route element={<ProtectedRoute />}>
          {/* Until the profile is complete, SetupGate sends every page to /app/setup. */}
          <Route element={<SetupGate />}>
            {setupRoutes.map(toRoute)}
            <Route element={<Layout />}>
              {appRoutes.map(toRoute)}
              <Route element={<ProtectedRoute admin />}>{adminRoutes.map(toRoute)}</Route>
            </Route>
          </Route>
        </Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  )
}
