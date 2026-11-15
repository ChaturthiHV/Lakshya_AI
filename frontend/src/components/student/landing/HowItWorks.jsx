import Icon from '../../ui/Icons'

const STEPS = [
  {
    n: 1,
    icon: 'user',
    title: 'Profile & Level',
    text: 'Select branch, semester, career goal and take a baseline assessment.',
    badge: 'bg-brand',
    ring: 'bg-brand-100 text-brand',
  },
  {
    n: 2,
    icon: 'network',
    title: 'Gap Analysis',
    text: 'Find missing skills using VTU-based prerequisite graphs.',
    badge: 'bg-[#2F6FDB]',
    ring: 'bg-[#E3EEFD] text-[#2F6FDB]',
  },
  {
    n: 3,
    icon: 'calendar',
    title: 'Roadmap',
    text: 'Get weekly & daily plans with exam-aware scheduling.',
    badge: 'bg-brand',
    ring: 'bg-brand-100 text-brand',
  },
  {
    n: 4,
    icon: 'refresh',
    title: 'Daily Recovery',
    text: 'Auto reschedule missed tasks with buffer time.',
    badge: 'bg-[#7C4DDB]',
    ring: 'bg-[#ECE6FB] text-[#7C4DDB]',
  },
  {
    n: 5,
    icon: 'book',
    title: 'Resources',
    text: 'Get study links, projects and courses for your level.',
    badge: 'bg-navy',
    ring: 'bg-[#E3EEFD] text-navy',
  },
  {
    n: 6,
    icon: 'bulb',
    title: 'Guidance',
    text: 'Track progress, risk status, reasons and chat with your personal AI copilot.',
    badge: 'bg-brand',
    ring: 'bg-[#E3F1FC] text-[#2F8FDB]',
  },
]

export default function HowItWorks() {
  return (
    <section id="how-it-works" className="mx-auto max-w-[1240px] scroll-mt-20 px-5 pt-14 md:px-8 lg:px-7">
      <div className="flex items-center justify-center gap-4 text-[12px] font-semibold uppercase tracking-[0.08em] text-brand">
        <span className="h-px w-10 bg-brand" />
        How Lakshya Works
        <span className="h-px w-10 bg-brand" />
      </div>
      <h2 className="mt-3 text-center text-[28px] font-bold text-navy sm:text-[32px]">
        From goal to placement <span className="text-brand">in 6 simple steps</span>
      </h2>
      <p className="mt-2 text-center text-[13.5px] text-ink/65">
        A complete, adaptive journey — built for your success.
      </p>

      <ol className="mt-10 grid gap-8 sm:grid-cols-2 lg:grid-cols-6 lg:gap-0">
        {STEPS.map((s, i) => (
          <li
            key={s.n}
            className={`relative lg:px-4 ${i > 0 ? 'lg:border-l lg:border-slate-100' : 'lg:pl-0'}`}
          >
            <div className="relative flex items-center">
              <span
                className={`absolute -left-1 -top-1 z-10 grid h-6 w-6 place-items-center rounded-full text-[12px] font-bold text-white shadow-soft ${s.badge}`}
              >
                {s.n}
              </span>
              <span className={`grid h-[54px] w-[54px] place-items-center rounded-full ${s.ring}`}>
                <Icon name={s.icon} className="h-7 w-7" strokeWidth={1.7} />
              </span>
              {i < STEPS.length - 1 && (
                <Icon
                  name="arrow"
                  className="absolute -right-4 top-1/2 hidden h-4 w-4 -translate-y-1/2 text-slate-400 lg:block"
                  strokeWidth={1.8}
                />
              )}
            </div>
            <h3 className="mt-4 text-[14px] font-semibold text-navy">{s.title}</h3>
            <p className="mt-1.5 text-[12px] leading-relaxed text-ink/65">{s.text}</p>
          </li>
        ))}
      </ol>
    </section>
  )
}
