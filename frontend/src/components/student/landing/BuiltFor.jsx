import Icon from '../../ui/Icons'
import StudentIllustration from './StudentIllustration'

const POINTS = [
  'VTU-specific study plans',
  'Career-focused skill building',
  'Smart reminders & progress tracking',
  'Simple, clear and personalised',
]

const PROMISES = [
  { title: 'Source-checked content', text: 'Every curated link, course and project row carries its source and the date it was checked.' },
  { title: 'Gemini is optional', text: 'Opt out of Gemini and the rule-based planner keeps working.' },
  { title: 'Private by design', text: 'Your USN stays on the backend. The AI copilot only sees a pseudonymous id.' },
]

export default function BuiltFor() {
  return (
    <section id="students" className="mx-auto grid max-w-[1240px] scroll-mt-20 gap-5 px-5 pt-12 md:px-8 lg:grid-cols-[1.35fr_1fr] lg:px-8">
      {/* built for */}
      <div className="grid items-center gap-2 rounded-2xl border border-brand-100 bg-gradient-to-br from-[#E9F6FB] via-brand-50 to-mist p-5 sm:grid-cols-[250px_1fr]">
        <StudentIllustration className="mx-auto w-full max-w-[260px]" />
        <div>
          <h2 className="text-[16px] font-bold text-navy">Built for Engineering Students</h2>
          <p className="mt-2 text-[12px] leading-relaxed text-ink/65">
            Whether you&apos;re aiming for a government job, private sector or higher studies — Lakshya
            keeps you focused, organised and ahead.
          </p>
          <ul className="mt-3 space-y-2">
            {POINTS.map((p) => (
              <li key={p} className="flex items-center gap-2.5 text-[12px] text-ink/80">
                <span className="grid h-4 w-4 place-items-center rounded-full bg-brand text-white">
                  <Icon name="check" className="h-3 w-3" strokeWidth={3.5} />
                </span>
                {p}
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* principles */}
      <div className="relative overflow-hidden rounded-2xl border border-brand-100 bg-gradient-to-br from-brand-50 to-mist p-5">
        <svg
          viewBox="0 0 160 90"
          className="pointer-events-none absolute right-4 top-3 h-20 w-40 opacity-60"
          aria-hidden="true"
        >
          <path d="M5 80l40-30 30 22 70-62" stroke="#8ED8B6" strokeWidth="7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
          <path d="M115 10h35v35" stroke="#8ED8B6" strokeWidth="7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
        <div className="relative flex items-center gap-4">
          <span className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-brand-100 text-brand">
            <Icon name="chart" className="h-7 w-7" strokeWidth={2.4} />
          </span>
          <h2 className="text-[17px] font-bold leading-snug text-navy">
            Honest by design.
            <br />
            No made-up numbers.
          </h2>
        </div>
        <ul className="relative mt-5 space-y-3">
          {PROMISES.map((p) => (
            <li key={p.title}>
              <div className="text-[13px] font-semibold text-navy">{p.title}</div>
              <div className="text-[11.5px] leading-snug text-ink/65">{p.text}</div>
            </li>
          ))}
        </ul>
      </div>
    </section>
  )
}
