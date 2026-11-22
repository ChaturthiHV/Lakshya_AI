import { NavLinks } from './PublicLinks'

// Blue footer bar, fixed to the bottom of the screen. Pages add pb-12 so nothing hides behind it.
export default function PublicFooter() {
  return (
    <footer className="fixed inset-x-0 bottom-0 z-50 h-11 bg-gradient-to-r from-lk-deep to-lk-btn font-ui text-white">
      <div className="mx-auto flex h-full max-w-[1560px] items-center justify-center gap-6 px-5 md:justify-between md:px-8 lg:px-12">
        <p className="text-[12px] text-white/80">
          © {new Date().getFullYear()} Lakshya AI. All rights reserved.
        </p>
        <NavLinks dark className="hidden items-center gap-6 text-[13px] md:flex" linkClass="py-1" />
      </div>
    </footer>
  )
}
