import { getSubjects, saveSubjectInputs } from '../../api/academics/subjects'
import SubjectCard from '../../components/academics/SubjectCard'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'
import NextStep from '../../components/student/NextStep'

export default function SubjectsPage() {
  const { data, loading, error, reload } = useAsync(getSubjects, [])
  if (loading) return <Spinner />
  if (error) return <Alert tone="error">{error.message}</Alert>
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Your subjects</h1>
      <p className="text-[13px] text-ink/65">
        Loaded from the VTU scheme for your branch and semester. Add difficulty, scores and dates so the
        planner can work around your exams.
      </p>
      {!data?.length ? (
        <EmptyState
          icon="book"
          title="No subjects found"
          action={
            <Button to="/app/profile" size="sm">
              Set branch and semester
            </Button>
          }
        >
          Subjects appear once your branch and semester are set and the scheme data has been imported.
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((s) => (
            <SubjectCard
              key={s.subject_id}
              subject={s}
              onSave={async (body) => {
                await saveSubjectInputs(s.subject_id, body)
                reload()
              }}
            />
          ))}
        </div>
      )}
      <NextStep to="/app/assessment" label="Check your skills">
        Rate or test the skills your goal needs, so we can see the gap.
      </NextStep>
    </div>
  )
}
