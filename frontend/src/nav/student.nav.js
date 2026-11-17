export default [
  { label: 'Home', to: '/app', icon: 'home', section: 'Overview', order: 10 },
  { label: 'Profile', to: '/app/profile', icon: 'user', section: 'Overview', order: 20 },
  { label: 'Assessment', to: '/app/assessment', icon: 'exam', section: 'Overview', order: 30 },
  { label: 'Job description', to: '/app/jd', icon: 'search', section: 'Overview', order: 40 },
  {
    label: 'Import data',
    to: '/app/admin/import',
    icon: 'database',
    section: 'Admin',
    order: 900,
    adminOnly: true,
  },
]
