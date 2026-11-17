import Badge from '../ui/Badge'
import Icon from '../ui/Icons'

export default function CourseCard({ course }) {
  return (
    <article className="flex h-full flex-col rounded-2xl border border-brand-100 bg-white p-4 shadow-soft">
      <p className="text-[11px] font-semibold uppercase tracking-wide text-brand">{course.provider}</p>
      <h3 className="mt-1 text-[14px] font-semibold leading-snug text-navy">{course.title}</h3>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {course.level && <Badge tone="blue">{course.level}</Badge>}
        {course.duration_hours != null && <Badge>{course.duration_hours} h</Badge>}
        {course.cost != null && <Badge tone="amber">{course.cost}</Badge>}
        {course.language && <Badge>{course.language}</Badge>}
      </div>
      <div className="mt-auto flex items-center justify-between pt-4">
        <span className="text-[10.5px] text-ink/45">
          {course.date_checked ? `Checked ${course.date_checked}` : ''}
        </span>
        <a
          href={course.url}
          target="_blank"
          rel="noopener noreferrer"
          className="inline-flex items-center gap-1 text-[12.5px] font-semibold text-brand-600 hover:underline"
        >
          Open <Icon name="external" className="h-3.5 w-3.5" />
        </a>
      </div>
    </article>
  )
}
