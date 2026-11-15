import { api } from '../client'

export const getBranches = () => api.get('/branches')
export const getCareerGoals = (branch) => api.get('/career-goals', { branch })
