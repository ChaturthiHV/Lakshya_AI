import { useState } from 'react'
import { getProjects, getRecommendedProjects } from '../../api/learning/projects'
import ProjectCard from '../../components/learning/ProjectCard'
import Alert from '../../components/ui/Alert'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function ProjectsPage() {
  const [tab, setTab] = useState('recommended')
  const [match, setMatch] = useState(true)
  const { data, loading, error } = useAsync(
    () => (tab === 'recommended' ? getRecommendedProjects() : getProjects(match)),
    [tab, match],
  )
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">VTU mini and major projects</h1>
      <div className="flex flex-wrap items-center gap-2" role="tablist" aria-label="Project list">
        {[
          ['recommended', 'Recommended for me'],
          ['all', 'All projects'],
        ].map(([k, label]) => (
          <button
            key={k}
            role="tab"
            aria-selected={tab === k}
            onClick={() => setTab(k)}
            className={`rounded-full px-5 py-2 text-[13px] font-semibold transition ${tab === k ? 'bg-brand text-white shadow-soft' : 'border border-brand-100 bg-white text-navy hover:bg-brand-50'}`}
          >
            {label}
          </button>
        ))}
        {tab === 'all' && (
          <label className="ml-3 flex items-center gap-2 text-[13px] text-ink/80">
            <input
              type="checkbox"
              checked={match}
              onChange={(e) => setMatch(e.target.checked)}
              className="accent-[#0E9F6E]"
            />{' '}
            Match my level
          </label>
        )}
      </div>
      {loading ? (
        <Spinner />
      ) : error ? (
        <Alert tone="error">{error.message}</Alert>
      ) : !data?.length ? (
        <EmptyState icon="cube" title="No projects to show">
          Project ideas are loaded from reviewed CSV files. Recommendations need a career goal and an
          assessment.
        </EmptyState>
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.map((p) => (
            <ProjectCard key={p.project_id} project={p} />
          ))}
        </div>
      )}
    </div>
  )
}
