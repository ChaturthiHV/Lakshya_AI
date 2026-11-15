import { api } from '../client'

// fit=true asks the backend to filter by the student's level and available time.
export const getCourseSuggestions = (fit) => api.get('/courses/suggestions', { fit: fit ? 'true' : '' })
export const getCourses = (params) => api.get('/courses', params)
