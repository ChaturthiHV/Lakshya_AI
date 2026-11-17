import { format } from 'date-fns'
import { useState } from 'react'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import ExamDateForm from './ExamDateForm'

export default function SubjectCard({ subject, onSave }) {
  const [open, setOpen] = useState(false)
  return (
    <article className="rounded-2xl border border-brand-100 bg-white p-4 shadow-soft">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-[11px] font-semibold uppercase tracking-wide text-brand">{subject.code}</p>
          <h3 className="text-[14.5px] font-semibold text-navy">{subject.name}</h3>
          <div className="mt-2 flex flex-wrap gap-1.5">
            {subject.credits != null && <Badge tone="blue">{subject.credits} credits</Badge>}
            {subject.type && <Badge>{subject.type}</Badge>}
            {subject.difficulty && <Badge tone="amber">{subject.difficulty}</Badge>}
            {subject.exam_date && (
              <Badge tone="navy">Exam {format(new Date(subject.exam_date), 'd MMM yyyy')}</Badge>
            )}
          </div>
          {subject.scheme_year && (
            <p className="mt-2 text-[11px] text-ink/50">Scheme {subject.scheme_year}</p>
          )}
        </div>
        <Button variant="outline" size="sm" onClick={() => setOpen((o) => !o)} aria-expanded={open}>
          {open ? 'Close' : 'Edit details'}
        </Button>
      </div>
      {subject.modules?.length > 0 && (
        <ol className="mt-3 list-decimal space-y-0.5 pl-5 text-[12px] text-ink/70">
          {subject.modules.map((m) => (
            <li key={m.module_no}>{m.module_title}</li>
          ))}
        </ol>
      )}
      {open && <ExamDateForm subject={subject} onSave={onSave} />}
    </article>
  )
}
