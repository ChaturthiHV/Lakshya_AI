import { api } from '../client'

// status: 'done' | 'partly' | 'missed'
export const checkIn = (taskId, status) => api.post('/checkin', { task_id: taskId, status })
