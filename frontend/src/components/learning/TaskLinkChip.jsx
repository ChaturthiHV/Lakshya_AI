import Icon from '../ui/Icons'

// One recommended link for a task (feature 42). planning's DayPlan imports this.
export default function TaskLinkChip({ link }) {
  if (!link?.url) return null
  return (
    <a
      href={link.url}
      target="_blank"
      rel="noopener noreferrer"
      className="inline-flex max-w-full items-center gap-1.5 rounded-full bg-brand-50 px-3 py-1 text-[11.5px] font-medium text-brand-600 hover:bg-brand-100"
    >
      <Icon name="book" className="h-3.5 w-3.5 shrink-0" />
      <span className="truncate">{link.title}</span>
      {link.duration_min != null && <span className="shrink-0 text-ink/50">· {link.duration_min} min</span>}
    </a>
  )
}
