import Icon from '../../ui/Icons'

const STEPS = [
  {
    icon: 'user',
    title: 'Profile & Level',
    text: 'Select branch, semester, career goal and take a baseline assessment.',
  },
  { icon: 'search', title: 'Gap Analysis', text: 'Find missing skills using VTU-based prerequisites.' },
  { icon: 'mapfold', title: 'Roadmap', text: 'Get weekly & daily plans with exam-aware scheduling.' },
  { icon: 'calcheck', title: 'Daily Recovery', text: 'Auto reschedule missed tasks with buffer time.' },
  { icon: 'book', title: 'Resources', text: 'Get study links, projects and courses for your level.' },
  { icon: 'trophy', title: 'Guidance', text: 'Track progress and chat with your AI copilot.', gold: true },
]

export default function HowItWorks() {
  return (
    <section id="how-it-works" className="mx-auto max-w-[1560px] scroll-mt-20 px-5 pt-14 md:px-8 lg:px-12">
      <div className="flex items-center justify-center gap-4 text-[12.5px] font-semibold uppercase tracking-[0.12em] text-lk-btn">
        <span className="h-px w-14 bg-lk-btn/30" />
        How Lakshya Works
        <span className="h-px w-14 bg-lk-btn/30" />
      </div>
      <h2 className="mt-2 text-center font-serif text-[30px] font-bold text-lk-navy sm:text-[36px]">
        From goal to placement in 6 simple steps
      </h2>
      <p className="mt-1 text-center text-[15px] text-lk-navy/80">
        A complete, adaptive journey — built for your success.
      </p>

      <ol className="mt-9 grid gap-x-3 gap-y-8 sm:grid-cols-2 lg:grid-cols-6">
        {STEPS.map((s, i) => (
          <li key={s.title} className="relative">
            <span className="absolute left-1/2 top-0 z-10 grid h-7 w-7 -translate-x-1/2 place-items-center rounded-full bg-lk-btn text-[13px] font-bold text-white shadow-soft">
              {i + 1}
            </span>
            <div className="mt-3.5 flex h-[calc(100%-0.875rem)] flex-col items-center rounded-2xl border border-white bg-white/90 px-4 pb-5 pt-6 text-center shadow-tile">
              <Icon
                name={s.icon}
                className={`h-8 w-8 ${s.gold ? 'text-[#E99A12]' : 'text-lk-btn'}`}
                strokeWidth={1.7}
              />
              <h3 className="mt-2 text-[15px] font-semibold text-lk-navy">{s.title}</h3>
              <p className="mt-1.5 text-[12.5px] leading-snug text-lk-navy/70">{s.text}</p>
            </div>
            {i < STEPS.length - 1 && (
              <Icon
                name="arrow"
                className="absolute -right-[15px] top-1/2 hidden h-4 w-4 -translate-y-1/2 text-lk-navy/50 lg:block"
                strokeWidth={1.8}
              />
            )}
          </li>
        ))}
      </ol>
    </section>
  )
}
