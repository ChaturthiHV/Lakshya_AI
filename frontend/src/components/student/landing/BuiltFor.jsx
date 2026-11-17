import { Link } from 'react-router-dom'
import Icon from '../../ui/Icons'

export default function BuiltFor() {
  return (
    <section
      id="students"
      className="relative z-10 mx-auto mt-10 max-w-[1560px] scroll-mt-20 px-5 md:px-8 lg:px-12"
    >
      <div className="relative overflow-hidden rounded-3xl bg-lk-deep shadow-tile">
        <div
          className="banner-art absolute inset-y-0 right-0 hidden w-[62%] bg-cover bg-center md:block"
          style={{ backgroundImage: "url('/assets/banner-students.webp')" }}
          aria-hidden="true"
        />
        <div className="relative z-10 flex flex-col gap-5 px-6 py-7 md:flex-row md:items-center md:justify-between md:px-8 md:py-8">
          <div className="flex gap-5">
            <span className="hidden w-[3px] shrink-0 rounded bg-lk-blue sm:block" />
            <div className="max-w-[620px]">
              <h2 className="font-serif text-[28px] font-bold leading-tight text-white sm:text-[32px]">
                Built for Engineering Students
              </h2>
              <p className="mt-1.5 text-[15px] leading-snug text-white/90">
                Whether you&apos;re aiming for a government job, private sector or higher studies — Lakshya is
                your trusted companion.
              </p>
            </div>
          </div>
          <Link
            to="/register"
            className="flex w-fit items-center gap-2.5 rounded-full bg-white px-6 py-3 text-[13.5px] font-semibold text-lk-navy shadow-soft transition hover:bg-lk-sky"
          >
            Start Your Journey <Icon name="arrow" className="h-4 w-4" strokeWidth={2.4} />
          </Link>
        </div>
      </div>
    </section>
  )
}
