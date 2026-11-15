import { api } from '../client'

export const getProgress = () => api.get('/progress')
export const getRisk = () => api.get('/risk')
