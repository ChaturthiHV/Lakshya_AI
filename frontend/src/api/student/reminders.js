import { api } from '../client'

export const listReminders = () => api.get('/reminders')
export const markReminderRead = (id) => api.post(`/reminders/${id}/read`)
export const markAllRead = () => api.post('/reminders/read-all')
