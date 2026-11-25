const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

const hh = (h) => `${String(h).padStart(2, '0')}:00`

// Compact weekly grid of the saved recurring timetable (periods spanning several hours are one block).
export default function WeeklyTimetable({ slots = [] }) {
  if (!slots.length) return null
  const first = Math.min(...slots.map((s) => s.start_hour))
  const last = Math.max(...slots.map((s) => s.end_hour))
  const hours = Array.from({ length: last - first }, (_, i) => first + i)
  const usesSunday = slots.some((s) => s.day_of_week === 6)
  const cols = usesSunday ? 7 : 6

  return (
    <div className="overflow-x-auto">
      <div
        className="grid min-w-[640px] gap-px overflow-hidden rounded-2xl border border-brand-100 bg-brand-100 text-[11.5px]"
        style={{
          gridTemplateColumns: `56px repeat(${cols}, minmax(0, 1fr))`,
          gridTemplateRows: `32px repeat(${hours.length}, 44px)`,
        }}
      >
        <div className="bg-brand-50" />
        {DAYS.slice(0, cols).map((d) => (
          <div key={d} className="grid place-items-center bg-brand-50 text-[11px] font-semibold uppercase tracking-wide text-ink/60">
            {d}
          </div>
        ))}

        {hours.map((h) => (
          <div
            key={`h${h}`}
            className="bg-white pr-2 pt-1 text-right font-mono text-[10.5px] text-ink/50"
            style={{ gridColumn: 1, gridRow: h - first + 2 }}
          >
            {hh(h)}
          </div>
        ))}
        {hours.flatMap((h) =>
          Array.from({ length: cols }, (_, c) => (
            <div key={`bg${h}-${c}`} className="bg-white" style={{ gridColumn: c + 2, gridRow: h - first + 2 }} />
          )),
        )}

        {slots.map((s, i) => {
          const lab = s.slot_type === 'lab'
          return (
            <div
              key={i}
              title={`${s.title}${s.room ? ` · ${s.room}` : ''} · ${hh(s.start_hour)}–${hh(s.end_hour)}`}
              className={`m-0.5 flex min-w-0 flex-col justify-center overflow-hidden rounded-lg border px-1.5 leading-tight ${
                lab ? 'border-violet-200 bg-violet-50 text-violet-900' : 'border-brand-200 bg-brand-100/70 text-navy'
              }`}
              style={{ gridColumn: s.day_of_week + 2, gridRow: `${s.start_hour - first + 2} / ${s.end_hour - first + 2}` }}
            >
              <span className="truncate font-semibold">{s.subject_code || s.title}</span>
              {s.subject_code && <span className="truncate text-[10.5px] opacity-75">{s.title}</span>}
            </div>
          )
        })}
      </div>
    </div>
  )
}
