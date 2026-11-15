import { api } from '../client'

export const getResources = (params) => api.get('/resources', params)
export const getVtuLinks = () => api.get('/resources/vtu')
