import { Bar, BarChart, Cell, ResponsiveContainer, XAxis } from 'recharts'
import { addDays, format } from 'date-fns'
import Icon from '../../ui/Icons'

// Static demo data for the landing-page preview.
const TODAY = new Date(2025, 3, 30)
const WEEK_START = new Date(2025, 3, 28)
const EXAM_DATE = new Date(2025, 4, 15)

const WEEK = [
  { d: 'Mon', v: 95, c: '#0E9F6E' },
  { d: 'Tue', v: 78, c: '#0E9F6E' },
  { d: 'Wed', v: 100, c: '#0E9F6E' },
  { d: 'Thu', v: 82, c: '#2F6FDB' },
  { d: 'Fri', v: 40, c: '#0E9F6E' },
  { d: 'Sat', v: 70, c: '#2F6FDB' },
  { d: 'Sun', v: 62, c: '#B9D4F5' },
]

const TASKS = [
  { title: 'DBMS Revision', sub: '(VTU - Unit 3 (Normalization))', time: '10:00 - 11:30 AM', done: true },
  { title: 'SQL Practice', sub: 'Hands-on | 20 problems', time: '2:00 - 3:30 PM', done: false },
  { title: 'Mini Project', sub: 'Build & Upload (Phase 1)', time: '5:00 - 6:30 PM', done: false },
]

const NAV = [
  { n: 'Home', i: 'home', active: true },
  { n: 'Plan', i: 'plan' },
  { n: 'Roadmaps', i: 'route' },
  { n: 'Skills', i: 'cube' },
  { n: 'Career', i: 'chart' },
  { n: 'Settings', i: 'gear' },
]

export default function DashboardPreview({ className = '' }) {
  return (
    <div
      className={`flex overflow-hidden rounded-2xl border border-brand-100 bg-white shadow-card ${className}`}
      aria-label="Illustrative dashboard layout (sample, not real data)"
    >
      {/* sidebar */}
      <aside className="hidden w-[118px] shrink-0 border-r border-slate-100 bg-white p-3 sm:block">
        <div className="mb-3 flex items-center gap-1.5">
          <img src="/assets/logo-mark.png" alt="" className="h-5 w-auto" />
          <span className="text-[13px] font-extrabold text-navy">Lakshya</span>
        </div>
        <ul className="space-y-1">
          {NAV.map((x) => (
            <li
              key={x.n}
              className={`flex items-center gap-2 rounded-md px-2 py-1.5 text-[9px] font-medium ${
                x.active ? 'bg-brand-100 text-brand-600' : 'text-ink/80'
              }`}
            >
              <Icon name={x.i} className="h-3 w-3" strokeWidth={2} />
              {x.n}
            </li>
          ))}
        </ul>
      </aside>

      {/* main */}
      <div className="min-w-0 flex-1 p-3.5">
        <div className="mb-3 flex items-start justify-between gap-3">
          <div>
            <h3 className="text-[11px] font-semibold text-ink">Good morning</h3>
            <p className="mt-0.5 text-[8.5px] text-brand-600">Your plan for today</p>
          </div>
          <div className="flex items-center gap-2 rounded-lg border border-brand-100 bg-brand-50 px-3 py-1.5">
            <span className="grid h-5 w-5 place-items-center rounded-full bg-brand text-white">
              <Icon name="check" className="h-3 w-3" strokeWidth={3} />
            </span>
            <div className="leading-tight">
              <div className="text-[9px] font-semibold text-brand-600">On Track</div>
              <div className="text-[7.5px] text-ink/60">Your plan is running smoothly</div>
            </div>
          </div>
        </div>

        <div className="grid grid-cols-1 gap-2.5 md:grid-cols-[1.2fr_1fr]">
          {/* today's plan */}
          <section className="rounded-xl border border-slate-100 p-3 shadow-soft">
            <div className="mb-2 flex items-center justify-between">
              <h4 className="text-[9.5px] font-semibold text-ink">Today&apos;s Plan</h4>
              <span className="text-[7.5px] text-ink/60">{format(TODAY, 'EEE, d MMM yyyy')}</span>
            </div>
            <ul className="space-y-2.5">
              {TASKS.map((t) => (
                <li key={t.title} className="flex items-start gap-2">
                  <span
                    className={`mt-0.5 grid h-3.5 w-3.5 shrink-0 place-items-center rounded-full border ${
                      t.done ? 'border-brand bg-brand text-white' : 'border-slate-300'
                    }`}
                  >
                    {t.done && <Icon name="check" className="h-2.5 w-2.5" strokeWidth={3.5} />}
                  </span>
                  <div className="min-w-0 flex-1">
                    <div className="text-[8.5px] font-semibold text-ink">{t.title}</div>
                    <div className="truncate text-[7px] text-ink/60">{t.sub}</div>
                  </div>
                  <span className="whitespace-nowrap text-[7.5px] text-ink/70">{t.time}</span>
                </li>
              ))}
            </ul>
          </section>

          {/* weekly progress */}
          <section className="rounded-xl border border-slate-100 p-3 shadow-soft">
            <div className="flex items-start justify-between">
              <div>
                <h4 className="text-[9.5px] font-semibold text-ink">Weekly Progress</h4>
                <p className="text-[7px] text-ink/60">
                  {format(WEEK_START, 'MMM d')} - {format(addDays(WEEK_START, 6), 'MMM d')}
                </p>
              </div>
              <span className="text-[9px] font-semibold text-brand-600">Sample</span>
            </div>
            <div className="mt-1 h-[62px]">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={WEEK} margin={{ top: 4, right: 2, left: 2, bottom: 0 }} barCategoryGap="28%">
                  <XAxis
                    dataKey="d"
                    axisLine={false}
                    tickLine={false}
                    tick={{ fontSize: 7, fill: '#64748B' }}
                    interval={0}
                  />
                  <Bar dataKey="v" radius={[3, 3, 3, 3]} isAnimationActive={false}>
                    {WEEK.map((w) => (
                      <Cell key={w.d} fill={w.c} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </section>
        </div>

        {/* bottom row */}
        <div className="mt-2.5 grid grid-cols-1 gap-2.5 md:grid-cols-[1.2fr_1fr]">
          <div className="hidden md:block" />
          <div className="grid grid-cols-2 gap-2.5">
            <section className="rounded-xl border border-slate-100 p-2.5 shadow-soft">
              <h4 className="flex items-center gap-1 text-[7.5px] font-semibold text-ink">
                <Icon name="calendar" className="h-2.5 w-2.5 text-navy" />
                Upcoming Exam
              </h4>
              <div className="mt-1.5 flex items-start gap-1">
                <Icon name="database" className="mt-0.5 h-2.5 w-2.5 text-navy" />
                <div className="text-[7px] leading-snug text-ink/80">
                  Database Management Systems
                  <div className="mt-1 text-[7px] text-ink/60">{format(EXAM_DATE, 'd MMM yyyy')}</div>
                </div>
              </div>
            </section>
            <section className="rounded-xl border border-slate-100 p-2.5 shadow-soft">
              <h4 className="flex items-center gap-1 text-[7.5px] font-semibold text-ink">
                <Icon name="plan" className="h-2.5 w-2.5 text-navy" />
                Career Progress
              </h4>
              <div className="mt-1.5 flex justify-between text-[7px] text-ink/80">
                <span>Skill Readiness</span>
                <span className="font-semibold">Sample</span>
              </div>
              <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-slate-100">
                <div className="h-full w-[62%] rounded-full bg-brand" />
              </div>
            </section>
          </div>
        </div>
      </div>
    </div>
  )
}
