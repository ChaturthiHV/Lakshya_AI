import { lazy, Suspense, useEffect, useState } from 'react'
import { Link, NavLink, Route, Routes } from 'react-router-dom'
import { format } from 'date-fns'
import { LayoutDashboard, Route as RouteIcon, Network, BookOpen, GraduationCap, FileSearch, MessageCircle, SlidersHorizontal, Upload, Bell, LogOut, Moon, Sun, Menu, X, ShieldCheck } from 'lucide-react'
import { getRoadmap, checkIn } from '../lib/api'
import { Drawer } from './ui'
import { Logo, Mark } from './Brand'
import Dashboard from '../pages/Dashboard'
import Roadmap from '../pages/Roadmap'
import Resources from '../pages/Resources'
import Academics from '../pages/Academics'
import JdAnalyzer from '../pages/JdAnalyzer'
import Copilot from '../pages/Copilot'
import Admin from '../pages/Admin'
import Onboarding from '../pages/Onboarding'
const Skills = lazy(() => import('../pages/Skills'))
const NAV = [['/', 'Home', LayoutDashboard, '#60A5FA'], ['/roadmap', 'Roadmap', RouteIcon, '#A78BFA'], ['/skills', 'Skills', Network, '#2DD4BF'], ['/resources', 'Resources', BookOpen, '#FB923C'], ['/academics', 'Academics', GraduationCap, '#4ADE80'], ['/jd', 'JD Analyzer', FileSearch, '#F472B6'], ['/copilot', 'Copilot', MessageCircle, '#FBBF24'], ['/setup', 'Edit plan', SlidersHorizontal, '#38BDF8'], ['/admin', 'Admin', Upload, '#94A3B8']]
const GRAD = 'bg-gradient-to-b from-[#0B1B3A] via-[#14308A] to-[#4C1D95]'
const BAR = 'fixed inset-x-0 z-20 h-16 bg-gradient-to-r from-[#0B1B3A] via-[#2554E8] to-[#7C3AED] text-white shadow-lift'
const LINE = 'absolute inset-x-0 h-1 bg-gradient-to-r from-[#2554E8] via-[#7C3AED] via-[#EC4899] to-[#FFB400]'
export default function Shell({ dark, toggle, logout }) {
  const [data, setData] = useState(null), [open, setOpen] = useState(null), [msg, setMsg] = useState(''), [err, setErr] = useState(''), [menu, setMenu] = useState(false)
  const name = localStorage.getItem('name') || ''
  const load = () => getRoadmap().then(setData).catch(e => setErr(e.message))
  useEffect(() => { load() }, [])
  useEffect(() => { const k = e => e.key === 'Escape' && setMenu(false); window.addEventListener('keydown', k); return () => window.removeEventListener('keydown', k) }, [])
  async function status(id, s) {
    const t = data.tasks.find(x => x.id === id)
    setData(await checkIn(id, s)); setOpen(null)
    setMsg(s === 'missed' ? `You missed "${t.title}". We moved it so your week still fits.` : '')
  }
  const item = ([to, l, I, c]) => <NavLink key={to} to={to} end onClick={() => setMenu(false)} className={({ isActive }) => `relative flex items-center gap-3 min-h-[44px] px-2 rounded-ctl text-sm font-semibold transition ${isActive ? 'bg-white/15 text-white' : 'text-[#C7D2F0] hover:bg-white/10'}`}>
    {({ isActive }) => <>{isActive && <span className="absolute left-0 inset-y-2 w-1 rounded-full bg-[#FFB400]" />}<span className="w-9 h-9 rounded-xl grid place-items-center shrink-0" style={{ background: c + '30', color: c }}><I size={20} strokeWidth={1.75} /></span>{l}</>}</NavLink>
  return <div className="min-h-screen flex flex-col">
    <a href="#main" className="sr-only focus:not-sr-only">Skip to content</a>
    {menu && <><div className="fixed inset-0 z-30 bg-navy/50" onClick={() => setMenu(false)} aria-hidden="true" />
      <aside aria-label="Menu" className={`slide-in fixed inset-y-0 left-0 z-40 w-72 max-w-[85vw] p-4 flex flex-col gap-1 ${GRAD} shadow-lift`}>
        <div className="flex items-center justify-between mb-4"><Logo light /><button aria-label="Close menu" onClick={() => setMenu(false)} className="w-11 h-11 grid place-items-center text-white"><X size={22} /></button></div>
        {NAV.map(item)}<button onClick={logout} className="mt-auto flex items-center gap-3 min-h-[44px] px-2 text-[#C7D2F0] font-semibold text-sm"><span className="w-9 h-9 rounded-xl grid place-items-center bg-white/10"><LogOut size={20} /></span>Log out</button></aside></>}
    <header className={`${BAR} top-0 `}><div className={`${LINE} top-0`} />
      <div className="h-full px-3 lg:px-6 flex items-center justify-between pt-1">
        <div className="flex items-center gap-2"><button aria-label="Open menu" aria-expanded={menu} onClick={() => setMenu(m => !m)} className="w-11 h-11 grid place-items-center rounded-ctl text-white hover:bg-white/15"><Menu size={24} /></button><Logo light /></div>
        <div className="flex items-center gap-1"><button aria-label="Notifications" className="w-11 h-11 grid place-items-center rounded-ctl text-white hover:bg-white/15"><Bell size={20} /></button>
          <button aria-label="Toggle dark mode" onClick={toggle} className="w-11 h-11 grid place-items-center rounded-ctl text-white hover:bg-white/15">{dark ? <Sun size={20} /> : <Moon size={20} />}</button>
          <span className="w-10 h-10 rounded-full grid place-items-center text-white font-semibold bg-gradient-to-br from-[#2554E8] to-[#C026D3] ml-1 ring-2 ring-white/60" title={name}>{name.slice(0, 1).toUpperCase() || 'L'}</span>
          <button onClick={logout} aria-label="Log out" className="flex items-center gap-1.5 min-h-[44px] px-3 rounded-ctl text-sm font-semibold text-white hover:bg-white/15"><LogOut size={18} /><span className="hidden sm:inline">Log out</span></button></div></div></header>
    <main id="main" className="flex-1 w-full max-w-[1200px] mx-auto px-4 lg:px-8 pt-24 pb-24">
      {err ? <p role="alert" className="bg-danger-bg text-danger rounded-card p-4">{err} Start the backend, then refresh.</p> : !data ? <div className="h-40 rounded-card bg-surface animate-pulse" /> :
        <Suspense fallback={null}><Routes><Route path="/setup" element={<Onboarding onDone={() => { load() }} />} /><Route path="/" element={<Dashboard data={data} onOpen={setOpen} />} /><Route path="/roadmap" element={<Roadmap data={data} onOpen={setOpen} msg={msg} />} /><Route path="/skills" element={<Skills />} /><Route path="/resources" element={<Resources />} /><Route path="/academics" element={<Academics />} /><Route path="/jd" element={<JdAnalyzer />} /><Route path="/copilot" element={<Copilot />} /><Route path="/admin" element={<Admin />} /></Routes></Suspense>}</main>
    <footer className={`${BAR} bottom-0 text-sm text-white/90`}><div className={`${LINE} top-0`} />
      <div className="h-full px-3 lg:px-6 flex items-center justify-between gap-3 pt-1"><span className="flex items-center gap-2"><Mark s={22} /><span>© {new Date().getFullYear()} Lakshya AI</span></span>
        <span className="hidden sm:block">Planning is rule-based. AI help is optional.</span>
        <span className="flex gap-4 font-semibold"><Link to="/terms" className="hover:text-[#FFC83D]">Terms</Link><Link to="/privacy" className="hover:text-[#FFC83D]">Privacy</Link></span></div></footer>
    <Drawer task={open} onClose={() => setOpen(null)} onStatus={status} /></div>
}
