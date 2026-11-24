import { useMemo, useState } from 'react'
import { getQuiz, submitAssessment } from '../../api/student/assessment'
import { getProfile } from '../../api/student/profile'
import LevelBadge from '../../components/student/LevelBadge'
import QuizQuestion from '../../components/student/QuizQuestion'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import EmptyState from '../../components/ui/EmptyState'
import Field from '../../components/ui/Field'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import NextStep from '../../components/student/NextStep'

export default function AssessmentPage() {
  const profile = useAsync(getProfile, [])
  const goalId = profile.data?.career_goal_id
  const quiz = useAsync(() => (goalId ? getQuiz(goalId) : null), [goalId])
  const [answers, setAnswers] = useState({})
  const [ratings, setRatings] = useState({})
  const [result, setResult] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)

  const skills = useMemo(() => {
    if (quiz.data?.skills) return quiz.data.skills
    const m = new Map()
    quiz.data?.questions?.forEach((q) =>
      m.set(q.skill_id, { skill_id: q.skill_id, name: q.skill_name || q.skill_id }),
    )
    return [...m.values()]
  }, [quiz.data])

  if (profile.loading || quiz.loading) return <Spinner />
  if (profile.error || quiz.error) return <Alert tone="error">{(profile.error || quiz.error).message}</Alert>
  if (!goalId)
    return (
      <EmptyState
        icon="target"
        title="Choose a career goal first"
        action={
          <Button to="/app/profile" size="sm">
            Go to profile
          </Button>
        }
      >
        The baseline assessment is built from your goal&apos;s skills.
      </EmptyState>
    )
  if (!quiz.data?.questions?.length)
    return (
      <EmptyState icon="exam" title="No questions yet for this goal">
        The question bank is loaded from reviewed CSV files. Ask your admin to import questions for these
        skills.
      </EmptyState>
    )

  const questions = quiz.data.questions
  const ready = questions.every((q) => answers[q.question_id]) && skills.every((s) => ratings[s.skill_id])

  async function submit() {
    setBusy(true)
    setErr(null)
    try {
      setResult(
        await submitAssessment({
          attempt_id: quiz.data.attempt_id,
          answers: Object.entries(answers).map(([question_id, option]) => ({ question_id, option })),
          self_ratings: Object.entries(ratings).map(([skill_id, rating]) => ({
            skill_id,
            rating: Number(rating),
          })),
        }),
      )
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (result) {
    return (
      <Card title="Your results">
        {result.score != null && (
          <p className="mb-3 text-[13px] text-ink/70">
            Quiz score: <b className="text-navy">{result.score}</b>
          </p>
        )}
        <ul className="space-y-2">
          {result.levels?.map((l) => (
            <li
              key={l.skill_id}
              className="flex items-center justify-between rounded-lg bg-mist px-3 py-2 text-[13px]"
            >
              <span>{l.name}</span>
              <LevelBadge level={l.level} />
            </li>
          ))}
        </ul>
        <div className="mt-4 flex gap-3">
          <Button to="/app/skill-gap" size="sm">
            See skill gaps
          </Button>
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setResult(null)
              setAnswers({})
              setRatings({})
              quiz.reload()
            }}
          >
            Retake
          </Button>
        </div>
      </Card>
    )
  }

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Baseline assessment</h1>
      <p className="text-[13px] text-ink/65">
        Answer the quiz, then rate yourself on each skill. Both feed your competency level.
      </p>
      <div className="space-y-4">
        {questions.map((q, i) => (
          <QuizQuestion
            key={q.question_id}
            q={q}
            index={i}
            value={answers[q.question_id]}
            onChange={(o) => setAnswers((a) => ({ ...a, [q.question_id]: o }))}
          />
        ))}
      </div>
      <Card title="Self-assessment">
        <div className="grid gap-3 sm:grid-cols-2">
          {skills.map((s) => (
            <Field
              key={s.skill_id}
              as="select"
              id={`r-${s.skill_id}`}
              label={s.name}
              value={ratings[s.skill_id] || ''}
              onChange={(e) => setRatings((r) => ({ ...r, [s.skill_id]: e.target.value }))}
            >
              <option value="">Rate yourself</option>
              <option value="1">1 · Never used it</option>
              <option value="2">2 · Know the basics</option>
              <option value="3">3 · Can do it with help</option>
              <option value="4">4 · Can do it alone</option>
              <option value="5">5 · Could teach it</option>
            </Field>
          ))}
        </div>
      </Card>
      {err && <Alert tone="error">{err}</Alert>}
      <Button disabled={!ready || busy} onClick={submit}>
        {busy ? 'Submitting…' : 'Submit assessment'}
      </Button>
      <NextStep to="/app/skill-gap" label="See your skill gap">
        Once you submit, your gap against the goal is ready to read.
      </NextStep>
    </div>
  )
}
