import { api } from '../client'

export const getGraph = (goalId) => api.get('/graph', { goal_id: goalId })
