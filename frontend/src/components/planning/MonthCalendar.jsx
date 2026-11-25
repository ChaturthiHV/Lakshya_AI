import {
  addMonths,
  eachDayOfInterval,
  endOfMonth,
  endOfWeek,
  format,
  isSameMonth,
  isToday,
  startOfMonth,
  startOfWeek,
} from 'date-fns'
import { EVENT_META, eventMeta } from './eventStyles'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

// Month grid (Monday first). `days` is the /calendar/month payload keyed by yyyy-MM-dd.
export default function MonthCalendar({ month, selected, days = {}, loading, onSelect, onMonthChange }) {
  const cells = eachDayOfInterval({
    start: startOfWeek(startOfMonth(month), { weekStartsOn: 1 }),
    end: endOfWeek(endOfMonth(month), { weekStartsOn: 1 }),
  })
  const navBtn =
    'grid h-9 w-9 place-items-center rounded-full border border-brand-100 bg-white text-navy transition hover:bg-brand-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-lk-blue/40'

  return (
    <div>
      <div className="mb-4 flex items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <button type="button" className={navBtn} onClick={() => onMonthChange(addMonths(month, -1))} aria-label="Previous month">
            ‹
          </button>
          <button type="button" className={navBtn} onClick={() => onMonthChange(addMonths(month, 1))} aria-label="Next month">
            ›
          </button>
          <h2 className="ml-1 whitespace-nowrap font-serif text-lg font-bold text-navy sm:text-xl">{format(month, 'MMMM yyyy')}</h2>
          {loading && <span className="ml-2 h-2 w-2 animate-pulse rounded-full bg-lk-blue" aria-label="Loading" />}
        </div>
        <button
          type="button"
          onClick={() => onSelect(format(new Date(), 'yyyy-MM-dd'), true)}
          className="rounded-full border border-brand-100 bg-white px-4 py-1.5 text-[12.5px] font-semibold text-lk-btn transition hover:bg-brand-50"
        >
          Today
        </button>
      </div>

      <div className="overflow-hidden rounded-2xl border border-brand-100">
        <div className="grid grid-cols-7 bg-brand-50 text-center text-[11px] font-semibold uppercase tracking-wide text-ink/60">
          {WEEKDAYS.map((w) => (
            <div key={w} className="py-2">
              {w}
            </div>
          ))}
        </div>

        <div className="grid grid-cols-7 gap-px bg-brand-100">
          {cells.map((day) => {
            const iso = format(day, 'yyyy-MM-dd')
            const info = days[iso]
            const inMonth = isSameMonth(day, month)
            const isSel = iso === selected
            const today = isToday(day)
            const events = info?.events || []
            const sunday = day.getDay() === 0

            return (
              <button
                key={iso}
                type="button"
                onClick={() => onSelect(iso)}
                aria-label={`${format(day, 'EEEE d MMMM')}${events.length ? `, ${events.length} academic events` : ''}`}
                aria-pressed={isSel}
                className={`group relative flex min-h-[64px] flex-col items-stretch gap-1 p-1.5 text-left transition sm:min-h-[104px] sm:p-2 focus:outline-none focus-visible:z-10 focus-visible:ring-2 focus-visible:ring-lk-blue ${
                  isSel ? 'z-10 bg-brand-50 ring-2 ring-lk-btn' : inMonth ? 'bg-white hover:bg-brand-50/60' : 'bg-mist/80 hover:bg-brand-50/40'
                }`}
              >
                <div className="flex items-center justify-between">
                  <span
                    className={`grid h-6 w-6 place-items-center rounded-full text-[12px] font-semibold ${
                      today
                        ? 'bg-lk-btn text-white'
                        : inMonth
                        ? sunday
                          ? 'text-rose-600'
                          : 'text-navy'
                        : 'text-ink/30'
                    }`}
                  >
                    {format(day, 'd')}
                  </span>
                  {inMonth && info?.class_periods > 0 && (
                    <span className="hidden text-[10.5px] font-medium text-ink/50 sm:inline">
                      {info.class_periods} {info.class_periods === 1 ? 'class' : 'classes'}
                    </span>
                  )}
                </div>

                {/* Desktop: event chips. Mobile: coloured dots. */}
                <div className="hidden min-w-0 flex-1 flex-col gap-0.5 sm:flex">
                  {events.slice(0, 2).map((e) => (
                    <span
                      key={e.event_id}
                      title={e.title}
                      className={`truncate rounded-md border px-1.5 py-0.5 text-[10.5px] font-semibold leading-tight ${eventMeta(e.type).chip} ${inMonth ? '' : 'opacity-60'}`}
                    >
                      {e.title}
                    </span>
                  ))}
                  {events.length > 2 && <span className="px-1 text-[10.5px] font-medium text-ink/55">+{events.length - 2} more</span>}
                </div>
                <div className="flex flex-wrap gap-0.5 sm:hidden">
                  {events.slice(0, 4).map((e) => (
                    <span key={e.event_id} className={`h-1.5 w-1.5 rounded-full ${eventMeta(e.type).dot}`} />
                  ))}
                </div>

                {inMonth && info?.learning_tasks > 0 && (
                  <span className="mt-auto hidden items-center gap-1 text-[10.5px] font-medium text-emerald-700 sm:flex">
                    <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />
                    {info.learning_done}/{info.learning_tasks} study
                  </span>
                )}
              </button>
            )
          })}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-[11.5px] text-ink/70">
        {Object.entries(EVENT_META).map(([k, m]) => (
          <span key={k} className="inline-flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${m.dot}`} />
            {m.label}
          </span>
        ))}
      </div>
    </div>
  )
}
