import { Link } from 'react-router-dom'
import { Moon, Sun } from 'lucide-react'
import { Logo, Mark } from './Brand'
import { Button } from './ui'
const BAR = 'fixed inset-x-0 z-20 h-16 bg-gradient-to-r from-[#0B1B3A] via-[#2554E8] to-[#7C3AED] text-white shadow-lift'
const LINE = 'absolute inset-x-0 top-0 h-1 bg-gradient-to-r from-[#2554E8] via-[#7C3AED] via-[#EC4899] to-[#FFB400]'
export default function Public({ children, dark, toggle }) {
  return <div className="min-h-screen pt-16 pb-16">
    <header className={`${BAR} top-0 `}><div className={LINE} /><div className="h-full max-w-6xl mx-auto px-4 pt-1 flex items-center justify-between">
      <Link to="/login"><Logo light /></Link>
      <div className="flex items-center gap-2"><button onClick={toggle} aria-label="Toggle dark mode" className="w-11 h-11 grid place-items-center rounded-ctl text-white">{dark ? <Sun size={20} /> : <Moon size={20} />}</button>
        <Link to="/login"><Button variant="secondary">Log in</Button></Link><Link to="/register" className="hidden sm:block"><Button variant="cta">Get started</Button></Link></div></div></header>
    {children}
    <footer className={`${BAR} bottom-0 text-sm text-white/90`}><div className={LINE} /><div className="h-full max-w-6xl mx-auto px-4 pt-1 flex items-center justify-between gap-3">
      <span className="flex items-center gap-2"><Mark s={22} />© {new Date().getFullYear()} Lakshya AI</span><span className="hidden sm:block">AI help never receives your name or email.</span>
      <span className="flex gap-4 font-semibold"><Link to="/terms" className="hover:text-[#FFC83D]">Terms</Link><Link to="/privacy" className="hover:text-[#FFC83D]">Privacy</Link></span></div></footer></div>
}
