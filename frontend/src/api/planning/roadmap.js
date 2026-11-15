import { api } from '../client'

export const getToday = () => api.get('/roadmap/today')
export const getWeek = (start) => api.get('/roadmap/week', { start })
export const regeneratePlan = () => api.post('/roadmap/regenerate')
export const setMinimumPlan = (enabled) => api.put('/roadmap/min-plan', { enabled })
export const getWhy = (taskId) => api.get(`/roadmap/tasks/${taskId}/why`)
