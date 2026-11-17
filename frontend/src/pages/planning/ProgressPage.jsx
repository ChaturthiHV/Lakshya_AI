import { getProgress, getRisk } from '../../api/planning/progress'
import RiskBadge from '../../components/planning/RiskBadge'
import VelocityChart from '../../components/planning/VelocityChart'
import Alert from '../../components/ui/Alert'
import Card from '../../components/ui/Card'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function ProgressPage() {
  const progress = useAsync(getProgress, [])
  const risk = useAsync(getRisk, [])
  if (progress.loading || risk.loading) return <Spinner />
  if (progress.error || risk.error)
    return <Alert tone="error">{(progress.error || risk.error).message}</Alert>
  const p = progress.data || {}
  const r = risk.data || {}
  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Progress</h1>
      <div className="grid gap-4 md:grid-cols-3">
        <Card title="Risk status">
          <RiskBadge status={r.status} />
          {r.reasons?.length > 0 && (
            <ul className="mt-3 list-disc space-y-1 pl-5 text-[12.5px] text-ink/70">
              {r.reasons.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          )}
        </Card>
        <Card title="Completion rate">
          <p className="text-3xl font-bold text-navy">
            {p.completion_rate != null ? `${Math.round(p.completion_rate * 100)}%` : '—'}
          </p>
        </Card>
        <Card title="Velocity">
          <p className="text-3xl font-bold text-navy">{p.velocity != null ? p.velocity : '—'}</p>
          <p className="mt-1 text-[11.5px] text-ink/55">tasks completed per day (recent average)</p>
        </Card>
      </div>
      <VelocityChart snapshots={p.snapshots} />
    </div>
  )
}
