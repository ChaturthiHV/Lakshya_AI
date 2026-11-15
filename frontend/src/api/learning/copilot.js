import { api } from '../client'

export const sendMessage = (message) => api.post('/copilot/chat', { message })
export const getHistory = () => api.get('/copilot/history')
export const getRecovery = () => api.get('/copilot/recovery')
