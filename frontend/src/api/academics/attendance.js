import { api } from '../client'

export const getAttendance = () => api.get('/attendance')
export const saveAttendance = (subjectId, body) => api.put(`/attendance/${subjectId}`, body)
