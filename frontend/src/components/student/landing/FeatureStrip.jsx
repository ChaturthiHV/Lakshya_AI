import Icon from '../../ui/Icons'

const FEATURES = [
  {
    icon: 'calendar',
    title: 'Exam-aware Planning',
    text: 'Automatically adjusts your schedule around exams, internals and attendance.',
  },
  {
    icon: 'refresh',
    title: 'Automatic Rescheduling',
    text: 'Missed tasks? We re-plan for you with buffer time and a minimum plan mode.',
  },
  {
    icon: 'target',
    title: 'Skill-gap Analysis',
    text: 'Find your skill gaps and get a personalised learning path based on VTU subjects.',
  },
  {
    icon: 'trend',
    title: 'Career Roadmaps',
    text: 'Get role-based skill mapping, job insights and a clear path to your dream career.',
  },
]

export default function FeatureStrip() {
  return (
    <section id="features" className="mx-auto max-w-[1240px] scroll-mt-20 px-5 md:px-8 lg:px-7">
      <div className="grid gap-6 rounded-2xl border border-brand-100 bg-gradient-to-r from-brand-50 to-mist px-6 py-6 sm:grid-cols-2 lg:grid-cols-4 lg:gap-0 lg:px-4">
        {FEATURES.map((f, i) => (
          <div
            key={f.title}
            className={`flex items-start gap-4 lg:px-5 ${i > 0 ? 'lg:border-l lg:border-brand-100' : ''}`}
          >
            <span className="grid h-14 w-14 shrink-0 place-items-center rounded-full bg-gradient-to-br from-[#16B27F] to-[#0B8A5F] text-white shadow-soft">
              <Icon name={f.icon} className="h-7 w-7" strokeWidth={1.9} />
            </span>
            <div>
              <h3 className="text-[14px] font-semibold text-navy">{f.title}</h3>
              <p className="mt-1.5 text-[12px] leading-relaxed text-ink/65">{f.text}</p>
            </div>
          </div>
        ))}
      </div>
    </section>
  )
}
