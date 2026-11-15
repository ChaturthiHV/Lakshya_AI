import { Link } from 'react-router-dom'
import DashboardPreview from './DashboardPreview'
import HeroIllustration from './HeroIllustration'
import Icon, { PlayCircle, Sparkle } from '../../ui/Icons'

export default function Hero() {
  return (
    <section className="relative overflow-hidden">
      <svg viewBox="0 0 90 100" className="pointer-events-none absolute -left-3 bottom-4 hidden h-28 w-24 lg:block" aria-hidden="true">
        <path d="M5 100C0 60 30 20 80 6c4 44-20 80-75 94z" fill="#3AA872" opacity=".85" />
        <path d="M8 98C30 66 52 40 76 14" stroke="#EAF8F1" strokeWidth="2" fill="none" />
      </svg>

      <div className="mx-auto grid max-w-[1240px] items-start gap-x-4 gap-y-8 px-5 pb-10 pt-10 md:px-8 lg:grid-cols-[minmax(0,1fr)_575px] lg:px-10 lg:pt-12">
        <div className="lg:pt-6">
          <span className="inline-flex items-center gap-2 rounded-full bg-brand-100 px-3.5 py-1.5 text-[12.5px] font-semibold text-brand-600">
            <Sparkle className="h-3.5 w-3.5" />
            Plan <i className="not-italic">•</i> Learn <i className="not-italic">•</i> Grow
          </span>

          <h1 className="mt-5 text-[40px] font-bold leading-[1.1] tracking-tight text-navy sm:text-5xl xl:text-[52px]">
            Study smarter.
            <br />
            Build <span className="text-brand">your future.</span>
          </h1>

          <p className="mt-6 max-w-[420px] text-[15px] leading-[1.7] text-ink/85">
            Lakshya adapts your daily study plans around VTU subjects, exams, attendance and your career goals — so you
            can stay on track academically and get job-ready.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Link
              to="/register"
              className="flex items-center gap-3 rounded-full bg-brand px-8 py-4 text-[14px] font-semibold text-white shadow-card transition hover:-translate-y-0.5 hover:bg-brand-600"
            >
              Build My Roadmap <Icon name="arrow" className="h-4 w-4" strokeWidth={2.4} />
            </Link>
            <a
              href="#how-it-works"
              className="flex items-center gap-2.5 rounded-full border-2 border-navy px-6 py-3.5 text-[13px] font-semibold text-navy transition hover:bg-navy hover:text-white"
            >
              <PlayCircle className="h-5 w-5" /> See How It Works
            </a>
          </div>
        </div>

        <div className="relative">
          <HeroIllustration className="-mb-1 w-full" />
          <DashboardPreview className="relative z-10" />
          <p className="mt-2 text-center text-[11px] text-ink/50">Illustration only: a sample layout, not real student data.</p>
        </div>
      </div>
    </section>
  )
}
