import { api } from '../client'

export const getSubjects = () => api.get('/subjects')
export const saveSubjectInputs = (subjectId, body) => api.put(`/subjects/${subjectId}/inputs`, body)
