import { lazy } from 'react'

const LandingPage = lazy(() => import('../pages/student/LandingPage'))
const LoginPage = lazy(() => import('../pages/student/LoginPage'))
const RegisterPage = lazy(() => import('../pages/student/RegisterPage'))
const DashboardPage = lazy(() => import('../pages/student/DashboardPage'))
const ProfilePage = lazy(() => import('../pages/student/ProfilePage'))
const AssessmentPage = lazy(() => import('../pages/student/AssessmentPage'))
const JDAnalysisPage = lazy(() => import('../pages/student/JDAnalysisPage'))
const SetupPage = lazy(() => import('../pages/student/SetupPage'))
const AdminImportPage = lazy(() => import('../pages/student/AdminImportPage'))

// public: no login needed. admin: admin role only. Others need login.
export default [
  { path: '/', element: <LandingPage />, public: true },
  { path: '/login', element: <LoginPage />, public: true },
  { path: '/register', element: <RegisterPage />, public: true },
  { path: '/app/setup', element: <SetupPage />, setup: true },
  { path: '/app', element: <DashboardPage /> },
  { path: '/app/profile', element: <ProfilePage /> },
  { path: '/app/assessment', element: <AssessmentPage /> },
  { path: '/app/jd', element: <JDAnalysisPage /> },
  { path: '/app/admin/import', element: <AdminImportPage />, admin: true },
]
