import { api } from '../client'

export const getProfile = () => api.get('/profile')
export const updateProfile = (body) => api.put('/profile', body)
export const getSkillLevels = () => api.get('/profile/skill-levels')
