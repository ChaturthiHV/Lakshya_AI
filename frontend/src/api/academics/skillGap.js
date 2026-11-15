import { api } from '../client'

export const getSkillGap = () => api.get('/skill-gap')
export const getFeasibility = (targetDate) => api.get('/skill-gap/feasibility', { target_date: targetDate })
export const getSkillCatalog = () => api.get('/skills')
