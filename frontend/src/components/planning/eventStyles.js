// Shared colours/labels for academic calendar event types (used by the month grid, day panel and upload summary).
export const EVENT_META = {
  semester_exam: { label: 'Semester exam', chip: 'border-rose-200 bg-rose-50 text-rose-800', dot: 'bg-rose-500' },
  internal: { label: 'Internal (CIE)', chip: 'border-amber-200 bg-amber-50 text-amber-900', dot: 'bg-amber-500' },
  assignment: { label: 'Assignment', chip: 'border-violet-200 bg-violet-50 text-violet-800', dot: 'bg-violet-500' },
  holiday: { label: 'Holiday', chip: 'border-emerald-200 bg-emerald-50 text-emerald-800', dot: 'bg-emerald-500' },
  event: { label: 'Event', chip: 'border-sky-200 bg-sky-50 text-sky-800', dot: 'bg-sky-500' },
}

export const eventMeta = (type) => EVENT_META[type] || EVENT_META.event
