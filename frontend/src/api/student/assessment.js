import { api } from '../client'

export const getQuiz = (goalId) => api.get('/assessment/quiz', { goal_id: goalId })
export const submitAssessment = (body) => api.post('/assessment/submit', body)
export const getAttempts = () => api.get('/assessment/attempts')
