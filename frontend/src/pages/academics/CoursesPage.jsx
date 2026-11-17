import { useState } from 'react'
import { getCourseSuggestions } from '../../api/academics/courses'
import CourseCard from '../../components/academics/CourseCard'
import Alert from '../../components/ui/Alert'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function CoursesPage() {
  const [fit, setFit] = useState(true)
  const { data, loading, error } = useAsync(() => getCourseSuggestions(fit), [fit])
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Courses for your gaps</h1>
      <label className="flex items-center gap-2 text-[13px] text-ink/80">
        <input
          type="checkbox"
          checked={fit}
          onChange={(e) => setFit(e.target.checked)}
          className="accent-[#0E9F6E]"
        />
        Only show courses that match my level and weekly study time
      </label>
      {loading ? (
        <Spinner />
      ) : error ? (
        <Alert tone="error">{error.message}</Alert>
      ) : !data?.length ? (
        <EmptyState icon="cube" title="No matching courses">
          Courses come from the reviewed course list. Try turning the filter off, or check back after a
          skill-gap analysis.
        </EmptyState>
      ) : (
        data.map((g) => (
          <section key={g.skill_id}>
            <h2 className="mb-2 text-[15px] font-semibold text-navy">{g.name}</h2>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {g.courses.map((c) => (
                <CourseCard key={c.course_id} course={c} />
              ))}
            </div>
          </section>
        ))
      )}
    </div>
  )
}
