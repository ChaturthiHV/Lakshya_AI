import { api } from '../client'

export const getProjects = (levelMatch) => api.get('/projects', { level_match: levelMatch ? 'true' : '' })
export const getRecommendedProjects = () => api.get('/projects/recommended')
