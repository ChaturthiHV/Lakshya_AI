import { format } from 'date-fns'
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import EmptyState from '../ui/EmptyState'

// snapshots: [{ date, planned, completed }] from the daily progress snapshots (feature 49)
export default function VelocityChart({ snapshots }) {
  if (!snapshots?.length)
    return (
      <EmptyState icon="chart" title="No progress snapshots yet">
        Snapshots are saved daily once you have a plan.
      </EmptyState>
    )
  const data = snapshots.map((s) => ({ ...s, day: format(new Date(s.date), 'd MMM') }))
  return (
    <div className="h-72 rounded-2xl border border-brand-100 bg-white p-4 shadow-soft">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data}>
          <CartesianGrid strokeDasharray="3 3" stroke="#E2E8F0" vertical={false} />
          <XAxis dataKey="day" tick={{ fontSize: 11 }} />
          <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
          <Tooltip />
          <Legend />
          <Bar dataKey="planned" name="Planned tasks" fill="#B9D4F5" radius={[4, 4, 0, 0]} />
          <Bar dataKey="completed" name="Completed tasks" fill="#0E9F6E" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
