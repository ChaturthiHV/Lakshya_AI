import { format } from 'date-fns'
import Badge from '../ui/Badge'
import EmptyState from '../ui/EmptyState'
import TaskLinkChip from '../learning/TaskLinkChip'
import CheckinButtons from './CheckinButtons'

const KIND = { academic: ['blue', 'Academic'], career: ['green', 'Career'], buffer: ['slate', 'Buffer'] }

// day: { date, tasks: [{ task_id, title, subject_name, kind, minutes, status, link }] }
export default function DayPlan({ day, onCheckin, onWhy, busyId, compact = false }) {
  const tasks = day?.tasks || []
  return (
    <div>
      {day?.date && (
        <h3 className="mb-2 text-[13px] font-semibold text-navy">
          {format(new Date(day.date), 'EEE, d MMM')}
        </h3>
      )}
      {tasks.length === 0 ? (
        <EmptyState icon="calendar" title="No tasks for this day" />
      ) : (
        <ul className="space-y-2">
          {tasks.map((t) => {
            const [tone, label] = KIND[t.kind] || ['slate', t.kind]
            return (
              <li key={t.task_id} className="rounded-xl border border-slate-100 bg-white p-3">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p
                      className={`text-[13px] font-semibold ${t.status === 'done' ? 'text-ink/50 line-through' : 'text-ink'}`}
                    >
                      {t.title}
                    </p>
                    <p className="text-[11.5px] text-ink/60">
                      {[t.subject_name, t.minutes != null && `${t.minutes} min`].filter(Boolean).join(' · ')}
                    </p>
                  </div>
                  <Badge tone={tone}>{label}</Badge>
                </div>
                {!compact && t.link && (
                  <div className="mt-2">
                    <TaskLinkChip link={t.link} />
                  </div>
                )}
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                  {onCheckin && t.kind !== 'buffer' && (
                    <CheckinButtons task={t} onCheckin={onCheckin} busy={busyId === t.task_id} />
                  )}
                  {onWhy && (
                    <button
                      type="button"
                      onClick={() => onWhy(t)}
                      className="text-[12px] font-medium text-brand-600 hover:underline"
                    >
                      Why this task?
                    </button>
                  )}
                </div>
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
