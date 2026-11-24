export default [
  { label: 'Home', to: '/app', icon: 'home', section: 'Start', order: 10 },
  { label: 'Edit profile', to: '/app/profile', icon: 'user', section: '1 · Your details', order: 20 },
  { label: 'Assessment', to: '/app/assessment', icon: 'exam', section: '3 · Your skills', order: 60 },
  { label: 'Job description', to: '/app/jd', icon: 'search', section: '3 · Your skills', order: 90 },
  {
    label: 'Import data',
    to: '/app/admin/import',
    icon: 'database',
    section: 'Admin',
    order: 900,
    adminOnly: true,
  },
]
