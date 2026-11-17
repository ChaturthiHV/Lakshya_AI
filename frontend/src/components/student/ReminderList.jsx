import { formatDistanceToNow } from 'date-fns'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import EmptyState from '../ui/EmptyState'

export default function ReminderList({ items, onRead, onReadAll }) {
  if (!items?.length)
    return (
      <EmptyState icon="bell" title="No reminders">
        Reminders created by the daily job appear here.
      </EmptyState>
    )
  const unread = items.filter((r) => !r.read).length
  return (
    <div>
      {unread > 0 && (
        <div className="mb-2 flex justify-end">
          <Button variant="ghost" size="sm" onClick={onReadAll}>
            Mark all read
          </Button>
        </div>
      )}
      <ul className="space-y-2">
        {items.map((r) => (
          <li
            key={r.id}
            className={`flex items-start justify-between gap-3 rounded-xl border px-4 py-3 text-[13px] ${r.read ? 'border-slate-100 bg-white text-ink/60' : 'border-brand-100 bg-brand-50 text-ink'}`}
          >
            <div>
              <p>{r.message}</p>
              <p className="mt-0.5 text-[11px] text-ink/50">
                {r.created_at ? formatDistanceToNow(new Date(r.created_at), { addSuffix: true }) : ''}
              </p>
            </div>
            {r.read ? (
              <Badge>Read</Badge>
            ) : (
              <Button variant="ghost" size="sm" onClick={() => onRead(r.id)}>
                Mark read
              </Button>
            )}
          </li>
        ))}
      </ul>
    </div>
  )
}
