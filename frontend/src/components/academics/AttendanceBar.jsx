import Badge from '../ui/Badge'

// item: { subject_name, held, attended, percentage, threshold, alert, classes_needed }
export default function AttendanceBar({ item }) {
  const pct = Math.max(0, Math.min(100, Number(item.percentage) || 0))
  const t = item.threshold
  return (
    <div className="rounded-xl border border-slate-100 bg-white p-4">
      <div className="flex items-center justify-between gap-3">
        <div>
          <p className="text-[13.5px] font-semibold text-navy">{item.subject_name}</p>
          <p className="text-[11.5px] text-ink/60">
            {item.attended ?? 0} of {item.held ?? 0} classes attended
          </p>
        </div>
        <Badge tone={item.alert ? 'red' : 'green'}>{pct.toFixed(1)}%</Badge>
      </div>
      <div
        className="relative mt-3 h-2 rounded-full bg-slate-100"
        role="progressbar"
        aria-valuenow={pct}
        aria-valuemin={0}
        aria-valuemax={100}
      >
        <div
          className={`h-full rounded-full ${item.alert ? 'bg-red-500' : 'bg-brand'}`}
          style={{ width: `${pct}%` }}
        />
        {t != null && (
          <span
            className="absolute -top-1 h-4 w-0.5 bg-navy"
            style={{ left: `${t}%` }}
            title={`${t}% threshold`}
          />
        )}
      </div>
      {item.alert && (
        <p className="mt-2 text-[12px] text-red-600">
          Below {t != null ? `${t}%` : 'the required %'}.
          {item.classes_needed != null &&
            ` Attend the next ${item.classes_needed} classes in a row to recover.`}
        </p>
      )}
    </div>
  )
}
