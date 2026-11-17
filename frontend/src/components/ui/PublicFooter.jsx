import { NavLinks } from './PublicLinks'

// Slim static footer, shown on login and register only (the landing page ends with its banner).
export default function PublicFooter() {
  return (
    <footer className="bg-lk-deep font-ui text-white">
      <div className="mx-auto flex max-w-[1560px] flex-col items-center justify-between gap-3 px-5 py-4 md:flex-row md:px-8 lg:px-12">
        <p className="text-[12px] text-white/70">© {new Date().getFullYear()} Lakshya. All rights reserved.</p>
        <NavLinks dark className="flex items-center gap-6 text-[13px]" linkClass="py-1" />
      </div>
    </footer>
  )
}
