import { api } from '../client'

export const analyzeJD = (body) => api.post('/jd/analyze', body)
export const saveJD = (body) => api.post('/jd/save', body)
export const getRoleGap = (analysisId) => api.get(`/jd/${analysisId}/role-gap`)
export const listJD = () => api.get('/jd')
