import { Navigate, Outlet, useLocation } from 'react-router-dom'
import useAuth from '../../hooks/useAuth'
import Spinner from '../ui/Spinner'

export default function ProtectedRoute({ admin = false }) {
  const { user, loading } = useAuth()
  const loc = useLocation()
  if (loading) return <Spinner full label="Loading your account…" />
  if (!user) return <Navigate to="/login" replace state={{ from: loc.pathname }} />
  if (admin && user.role !== 'admin') return <Navigate to="/app" replace />
  return <Outlet />
}
