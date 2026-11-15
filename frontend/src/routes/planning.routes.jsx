import { lazy } from 'react'

const RoadmapPage = lazy(() => import('../pages/planning/RoadmapPage'))
const ProgressPage = lazy(() => import('../pages/planning/ProgressPage'))

export default [
  { path: '/app/roadmap', element: <RoadmapPage /> },
  { path: '/app/progress', element: <ProgressPage /> },
]
