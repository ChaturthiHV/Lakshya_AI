import Icon from '../../ui/Icons'

const FEATURES = [
  {
    icon: 'calendar',
    title: 'Exam-aware Planning',
    text: 'Automatically adjust your study plan around exams and internals.',
    tint: 'bg-[#DCE7FD] text-[#2F66E0]',
  },
  {
    icon: 'refresh',
    title: 'Automatic Rescheduling',
    text: 'Missed tasks? We re-plan for you with buffer time.',
    tint: 'bg-[#E9E2FB] text-[#6D4AE0]',
  },
  {
    icon: 'chart',
    title: 'Skill-gap Analysis',
    text: 'Find your skill gaps and get a personalised learning path.',
    tint: 'bg-[#D7F2E4] text-[#16A06A]',
  },
  {
    icon: 'briefcase',
    title: 'Career Roadmaps',
    text: 'Get role-based skill mapping and clear career guidance.',
    tint: 'bg-[#FFE8CC] text-[#F28A12]',
  },
]

export default function FeatureStrip() {
  return (
    <section
      id="features"
      className="relative z-10 mx-auto -mt-6 max-w-[1560px] scroll-mt-20 px-5 md:px-8 lg:px-12"
    >
      <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        {FEATURES.map((f) => (
          <li
            key={f.title}
            className="flex items-center gap-4 rounded-2xl border border-white bg-white/90 p-5 shadow-tile"
          >
            <span className={`grid h-[72px] w-[72px] shrink-0 place-items-center rounded-full ${f.tint}`}>
              <Icon name={f.icon} className="h-9 w-9" strokeWidth={1.7} />
            </span>
            <div>
              <h3 className="font-serif text-[19px] font-bold leading-tight text-lk-navy">{f.title}</h3>
              <p className="mt-1.5 text-[13.5px] leading-snug text-lk-navy/70">{f.text}</p>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}
