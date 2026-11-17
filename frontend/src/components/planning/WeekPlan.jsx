import { format } from 'date-fns'
import Card from '../ui/Card'
import DayPlan from './DayPlan'

// week: { week_start, days: [...], buffer_minutes, min_plan }
export default function WeekPlan({ week, onCheckin, onWhy, busyId }) {
  return (
    <div>
      {week.buffer_minutes != null && (
        <p className="mb-3 text-[12px] text-ink/60">
          Buffer kept this week for overruns: {week.buffer_minutes} min
        </p>
      )}
      <div className="grid gap-4 md:grid-cols-2">
        {week.days.map((d) => (
          <Card key={d.date} title={format(new Date(d.date), 'EEEE')}>
            <DayPlan day={{ ...d, date: null }} onCheckin={onCheckin} onWhy={onWhy} busyId={busyId} />
          </Card>
        ))}
      </div>
    </div>
  )
}
