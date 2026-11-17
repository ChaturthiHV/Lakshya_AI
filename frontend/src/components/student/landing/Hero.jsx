import { Link } from 'react-router-dom'
import Icon from '../../ui/Icons'

export default function Hero() {
  return (
    <section className="relative">
      <div className="mx-auto grid max-w-[1560px] items-center gap-x-2 gap-y-6 px-5 pb-16 pt-10 md:px-8 lg:px-12 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:pb-20 lg:pt-10">
        <div className="relative z-10">
          <h1 className="font-serif text-[44px] font-bold leading-[1.04] tracking-tight text-lk-navy sm:text-[56px] xl:text-[64px]">
            Study smarter.
            <br />
            Build your{' '}
            <span className="relative inline-block text-lk-blue">
              future.
              <svg
                viewBox="0 0 160 14"
                className="absolute -bottom-2 left-0 h-3 w-full"
                preserveAspectRatio="none"
                aria-hidden="true"
              >
                <path
                  d="M2 10C40 3 100 2 158 7"
                  stroke="currentColor"
                  strokeWidth="2.6"
                  fill="none"
                  strokeLinecap="round"
                />
              </svg>
            </span>
          </h1>

          <p className="mt-7 max-w-[470px] text-[16px] leading-[1.6] text-lk-navy/85">
            Lakshya adapts your daily study plans around VTU subjects, exams, attendance and your career goals
            — so you can stay on track academically and get job-ready.
          </p>

          <div className="mt-8 flex flex-wrap items-center gap-4">
            <Link
              to="/register"
              className="flex items-center gap-3 rounded-full bg-lk-btn px-7 py-3.5 text-[14px] font-semibold text-white shadow-tile transition hover:bg-lk-deep"
            >
              Build My Roadmap <Icon name="arrow" className="h-4 w-4" strokeWidth={2.4} />
            </Link>
            <a
              href="#how-it-works"
              className="flex items-center gap-2.5 rounded-full border border-lk-btn/60 bg-white/50 px-6 py-3.5 text-[14px] font-semibold text-lk-btn transition hover:bg-white"
            >
              <Icon name="play" className="h-3.5 w-3.5" /> See How It Works
            </a>
          </div>
        </div>

        <img
          src="/assets/hero-student.webp"
          alt="A student studying at a desk with a laptop and stacked DBMS, Data Structures and Operating Systems books, with a college building behind"
          width="960"
          height="350"
          className="hero-art w-full"
        />
      </div>
    </section>
  )
}
