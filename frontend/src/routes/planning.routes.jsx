import { lazy } from 'react'

const RoadmapPage = lazy(() => import('../pages/planning/RoadmapPage'))
const CalendarPage = lazy(() => import('../pages/planning/CalendarPage'))
const ProgressPage = lazy(() => import('../pages/planning/ProgressPage'))

export default [
  { path: '/app/roadmap', element: <RoadmapPage /> },
  { path: '/app/calendar', element: <CalendarPage /> },
  { path: '/app/progress', element: <ProgressPage /> },
]
