import { getGraph } from '../../api/academics/graph'
import { getProfile } from '../../api/student/profile'
import PrereqGraph from '../../components/academics/PrereqGraph'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import EmptyState from '../../components/ui/EmptyState'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function GraphPage() {
  const profile = useAsync(getProfile, [])
  const goalId = profile.data?.career_goal_id
  const graph = useAsync(() => (goalId ? getGraph(goalId) : null), [goalId])

  if (profile.loading || graph.loading) return <Spinner />
  if (profile.error || graph.error)
    return <Alert tone="error">{(profile.error || graph.error).message}</Alert>

  return (
    <div className="space-y-4">
      <p className="text-[12px] font-semibold uppercase tracking-[0.08em] text-brand">Career roadmap</p>
      <h1 className="text-3xl font-bold text-navy">
        From VTU subjects to <span className="text-brand">job-ready skills</span>
      </h1>
      <p className="max-w-2xl text-[14px] leading-relaxed text-ink/70">
        Each VTU subject feeds the skills it builds, and those skills lead to your goal. Advanced topics
        unlock once their prerequisites reach the needed level.
      </p>
      {!goalId ? (
        <EmptyState
          icon="network"
          title="Choose a career goal"
          action={
            <Button to="/app/career-goal" size="sm">
              Choose goal
            </Button>
          }
        >
          The graph is drawn for your chosen goal.
        </EmptyState>
      ) : !graph.data?.nodes?.length ? (
        <EmptyState icon="network" title="No graph data for this goal yet">
          Prerequisite edges are loaded from reviewed CSV files.
        </EmptyState>
      ) : (
        <PrereqGraph graph={graph.data} />
      )}
    </div>
  )
}
