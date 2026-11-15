import { Link } from 'react-router-dom'
import Logo from './Logo'

const LINKS = [
  { label: 'Home', to: '/' },
  { label: 'Features', to: { pathname: '/', hash: '#features' } },
  { label: 'How It Works', to: { pathname: '/', hash: '#how-it-works' } },
  { label: 'For Students', to: { pathname: '/', hash: '#students' } },
  { label: 'Log in', to: '/login' },
]

export default function PublicFooter() {
  return (
    <footer className="bg-navy text-white">
      <div className="mx-auto flex max-w-[1240px] flex-col items-center gap-6 px-5 py-7 md:px-8 lg:h-[104px] lg:flex-row lg:justify-between lg:py-0">
        <Logo light compact className="[&_img]:h-11" />
        <nav className="flex flex-wrap justify-center gap-x-8 gap-y-2" aria-label="Footer">
          {LINKS.map((l) => (
            <Link key={l.label} to={l.to} className="text-[11px] font-medium text-white/90 hover:text-brand-100">
              {l.label}
            </Link>
          ))}
        </nav>
        <p className="text-[10.5px] text-white/85">© {new Date().getFullYear()} Lakshya. All rights reserved.</p>
      </div>
    </footer>
  )
}
