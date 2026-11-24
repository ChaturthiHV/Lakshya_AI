import { api } from '../client'

export const getTimeline = (date) => api.get('/calendar/timeline', date ? { date } : undefined)

export async function uploadTimetable(file) {
  const form = new FormData()
  form.append('file', file)
  return api.upload('/calendar/upload-timetable', form)
}

export const markSlotBusy = (date, hour, reason = '') =>
  api.post('/calendar/busy', { date, hour, reason })

export const clearSlot = (slotId) => api.del(`/calendar/slot/${slotId}`)

export const moveTaskSlot = (taskId, date, hour) =>
  api.post('/calendar/move-task', { task_id: taskId, date, hour })
