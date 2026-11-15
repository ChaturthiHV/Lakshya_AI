import { lazy } from 'react'

const ResourcesPage = lazy(() => import('../pages/learning/ResourcesPage'))
const ProjectsPage = lazy(() => import('../pages/learning/ProjectsPage'))
const CopilotPage = lazy(() => import('../pages/learning/CopilotPage'))

export default [
  { path: '/app/resources', element: <ResourcesPage /> },
  { path: '/app/projects', element: <ProjectsPage /> },
  { path: '/app/copilot', element: <CopilotPage /> },
]
