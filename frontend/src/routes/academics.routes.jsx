import { lazy } from 'react'

const SubjectsPage = lazy(() => import('../pages/academics/SubjectsPage'))
const AttendancePage = lazy(() => import('../pages/academics/AttendancePage'))
const CareerGoalPage = lazy(() => import('../pages/academics/CareerGoalPage'))
const SkillGapPage = lazy(() => import('../pages/academics/SkillGapPage'))
const GraphPage = lazy(() => import('../pages/academics/GraphPage'))
const CoursesPage = lazy(() => import('../pages/academics/CoursesPage'))

export default [
  { path: '/app/subjects', element: <SubjectsPage /> },
  { path: '/app/attendance', element: <AttendancePage /> },
  { path: '/app/career-goal', element: <CareerGoalPage /> },
  { path: '/app/skill-gap', element: <SkillGapPage /> },
  { path: '/app/graph', element: <GraphPage /> },
  { path: '/app/courses', element: <CoursesPage /> },
]
