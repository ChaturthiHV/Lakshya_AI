import Button from '../ui/Button'

const OPTIONS = [
  ['done', 'Done', 'primary'],
  ['partly', 'Partly done', 'outline'],
  ['missed', 'Missed', 'ghost'],
]

export default function CheckinButtons({ task, onCheckin, busy }) {
  return (
    <div className="flex flex-wrap gap-1.5" role="group" aria-label={`Check in: ${task.title}`}>
      {OPTIONS.map(([status, label, variant]) => (
        <Button
          key={status}
          size="sm"
          variant={task.status === status ? 'primary' : variant}
          disabled={busy}
          aria-pressed={task.status === status}
          onClick={() => onCheckin(task, status)}
        >
          {label}
        </Button>
      ))}
    </div>
  )
}
