import { getSubjects } from '../../api/academics/subjects'
import { getProfile, getSkillLevels } from '../../api/student/profile'
import useAsync from '../../hooks/useAsync'
import Button from '../ui/Button'
import Card from '../ui/Card'

// The setup path, in the order the app needs it. Each step is done when the data it produces exists,
// so the checklist cannot drift from what the planner actually uses.
export function buildSteps({ subjects, levels, hasPlan }) {
  const touched = (subjects || []).some((s) => s.exam_date || s.difficulty)
  return [
    {
      key: 'subjects',
      title: 'Add exam dates and difficulty for your subjects',
      why: 'Lets the plan put the nearest and hardest exams first.',
      to: '/app/subjects',
      cta: 'Open subjects',
      done: touched,
    },
    {
      key: 'assessment',
      title: 'Check your current skill levels',
      why: 'Shows the gap between where you are and your goal.',
      to: '/app/assessment',
      cta: 'Take assessment',
      done: (levels || []).length > 0,
    },
    {
      key: 'plan',
      title: 'Open your weekly plan',
      why: 'Turns the gap and your exams into tasks for each day.',
      to: '/app/roadmap',
      cta: 'Build plan',
      done: Boolean(hasPlan),
    },
  ]
}

function Tick({ done }) {
  return done ? (
    <span className="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-emerald-500 text-[12px] font-bold text-white" aria-label="Done">
      ✓
    </span>
  ) : (
    <span className="h-6 w-6 shrink-0 rounded-full border-2 border-brand-200" aria-label="Not done" />
  )
}

export default function GetStarted({ hasPlan }) {
  const profile = useAsync(getProfile, [])
  const subjects = useAsync(getSubjects, [])
  const levels = useAsync(getSkillLevels, [])
  if (profile.loading || subjects.loading || levels.loading) return null
  if (profile.error || subjects.error || levels.error) return null // the page's own cards report errors

  const steps = buildSteps({ subjects: subjects.data, levels: levels.data, hasPlan })
  const doneCount = steps.filter((s) => s.done).length
  if (doneCount === steps.length) return null
  const nextIdx = steps.findIndex((s) => !s.done)

  return (
    <Card title={`Get started: ${doneCount} of ${steps.length} done`}>
      <div className="mb-4 h-2 overflow-hidden rounded-full bg-brand-50" aria-hidden="true">
        <div className="h-full rounded-full bg-lk-btn transition-all" style={{ width: `${(doneCount / steps.length) * 100}%` }} />
      </div>
      <ol className="space-y-2">
        {steps.map((s, i) => (
          <li
            key={s.key}
            className={`flex flex-wrap items-center gap-3 rounded-xl px-3 py-2.5 ${
              i === nextIdx ? 'bg-brand-50 ring-1 ring-brand-200' : ''
            }`}
          >
            <Tick done={s.done} />
            <div className="min-w-0 flex-1">
              <p className={`text-[13.5px] font-semibold ${s.done ? 'text-ink/50 line-through' : 'text-navy'}`}>
                {i + 1}. {s.title}
              </p>
              {!s.done && <p className="text-[12px] text-ink/60">{s.why}</p>}
            </div>
            {i === nextIdx && (
              <Button to={s.to} size="sm">
                {s.cta} →
              </Button>
            )}
          </li>
        ))}
      </ol>
    </Card>
  )
}
