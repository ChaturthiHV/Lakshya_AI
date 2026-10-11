import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { Mail, Lock, User, Eye, EyeOff, MailCheck, CalendarCheck, Network, ShieldCheck } from 'lucide-react'
import { post } from '../lib/api'
import { Button } from '../components/ui'
import { Rings } from '../components/Brand'
const PERKS = [[CalendarCheck, '#FFC83D', 'A plan that adapts when you miss a day'], [Network, '#2DD4BF', 'Skills that unlock in the right order'], [ShieldCheck, '#F472B6', 'Private: AI never sees your name or email']]
const LEVELS = [['Too weak', '#D92D3A'], ['Weak', '#D92D3A'], ['Fair', '#F59E0B'], ['Good', '#2554E8'], ['Strong', '#16A34A']]
const score = p => [p.length >= 8, /[a-z]/.test(p) && /[A-Z]/.test(p), /\d/.test(p), /[^A-Za-z0-9]/.test(p)].filter(Boolean).length
const CID = import.meta.env.VITE_GOOGLE_CLIENT_ID

function GoogleButton({ onCred }) {
  const box = useRef(null)
  useEffect(() => {
    if (!CID) return
    const go = () => { window.google.accounts.id.initialize({ client_id: CID, callback: r => onCred(r.credential) }); window.google.accounts.id.renderButton(box.current, { theme: 'outline', size: 'large', text: 'continue_with', width: 320 }) }
    if (window.google?.accounts) return go()
    const s = document.createElement('script'); s.src = 'https://accounts.google.com/gsi/client'; s.async = true; s.onload = go; document.head.appendChild(s)
  }, [])
  if (!CID) return <button type="button" disabled title="Add VITE_GOOGLE_CLIENT_ID to enable" className="w-full min-h-[44px] rounded-ctl border border-line bg-surface text-ink-soft text-sm font-semibold">Continue with Google (needs setup)</button>
  return <div ref={box} className="flex justify-center min-h-[44px]" />
}

export default function Auth({ mode, onAuth }) {
  const reg = mode === 'register', nav = useNavigate()
  const [f, setF] = useState({ name: '', email: '', password: '', confirm: '' }), [show, setShow] = useState(false), [ok, setOk] = useState(false)
  const [err, setErr] = useState(''), [busy, setBusy] = useState(false), [sent, setSent] = useState(null), [note, setNote] = useState('')
  const sc = score(f.password), [lbl, col] = LEVELS[sc]
  const valid = f.password.length >= 8 && /[A-Za-z]/.test(f.password) && /\d/.test(f.password)
  async function submit(e) {
    e.preventDefault(); setErr('')
    if (reg && !valid) return setErr('Use at least 8 characters with a letter and a number.')
    if (reg && f.password !== f.confirm) return setErr('The two passwords do not match.')
    if (reg && !ok) return setErr('Accept the Terms and Privacy Policy to continue.')
    setBusy(true)
    try {
      if (reg) { const r = await post('/api/auth/register', { name: f.name, email: f.email, password: f.password, accepted: ok }); setSent(r) }
      else { const r = await post('/api/auth/login', { email: f.email, password: f.password }); onAuth(r.token, r.name); nav('/') }
    } catch (x) { setErr(x.message) } setBusy(false)
  }
  async function google(cred) { try { const r = await post('/api/auth/google', { credential: cred }); onAuth(r.token, r.name); nav('/') } catch (x) { setErr(x.message) } }
  async function resend(email) { const r = await post('/api/auth/resend', { email }); setNote(r.emailed ? 'Sent. Check your inbox and spam folder.' : 'Email sending is not set up on this server. The link was printed in the backend terminal.') }
  const field = ({ k, label, type = 'text', I, eye }) => <label key={k} className="block text-sm font-semibold mb-4">{label}<span className="relative block mt-1"><I size={18} className="absolute left-3 top-3.5 text-ink-soft" />
    <input required type={eye && show ? 'text' : type} value={f[k]} onChange={e => setF({ ...f, [k]: e.target.value })} className="w-full h-12 pl-10 pr-12 rounded-ctl border border-line bg-card font-normal focus:border-primary focus:outline-none focus:ring-4 focus:ring-primary/20" />
    {eye && <button type="button" onClick={() => setShow(!show)} aria-label={show ? 'Hide password' : 'Show password'} className="absolute right-1 top-1 w-10 h-10 grid place-items-center text-ink-soft">{show ? <EyeOff size={18} /> : <Eye size={18} />}</button>}</span></label>
  return <div className="relative overflow-hidden min-h-[calc(100vh-8rem)] grid place-items-center px-4 py-10 bg-gradient-to-br from-[#E8EEFF] via-[#F3E8FF] to-[#FFF4D6] dark:from-[#0B1B3A] dark:via-[#1E1B4B] dark:to-[#0F2E33]">
    <div className="absolute -top-24 -left-24 w-80 h-80 rounded-full bg-[#7C3AED]/30 blur-3xl animate-pulse" /><div className="absolute bottom-0 right-0 w-96 h-96 rounded-full bg-[#FF6B4A]/25 blur-3xl animate-pulse" /><div className="absolute top-1/3 right-1/4 w-64 h-64 rounded-full bg-[#2DD4BF]/25 blur-3xl animate-pulse" />
    <div className="relative w-full max-w-4xl grid lg:grid-cols-2 rounded-hero overflow-hidden shadow-lift border border-line bg-card">
      <div className="hidden lg:flex relative flex-col justify-between p-10 text-white bg-gradient-to-br from-[#0B1B3A] via-[#2554E8] to-[#C026D3]"><Rings className="absolute -top-20 -right-28 opacity-25" />
        <div className="relative"><h2 className="text-3xl">Hit your semester and career target</h2><p className="text-[#E8EEFF] mt-2">Lakshya means target.</p></div>
        <ul className="relative space-y-4">{PERKS.map(([I, c, t]) => <li key={t} className="flex items-center gap-3"><span className="w-10 h-10 rounded-xl grid place-items-center bg-white/15" style={{ color: c }}><I size={22} /></span><span className="text-sm">{t}</span></li>)}</ul></div>
      {sent ? <div className="p-6 lg:p-10 flex flex-col justify-center"><span className="w-16 h-16 rounded-2xl grid place-items-center bg-ok-bg text-ok mb-4"><MailCheck size={32} /></span>
        <h1 className="text-3xl mb-2">Check your email</h1><p className="text-ink-soft">We sent a confirmation link to <b className="text-ink">{sent.email}</b>. Open it to activate your account. The link works for 24 hours.</p>
        {!sent.emailed && <p className="text-sm bg-info-bg text-info rounded-ctl p-3 mt-4">Email sending is not set up on this server yet, so the link was printed in the backend terminal. Open that link to continue.</p>}
        {note && <p role="status" className="text-sm text-ok mt-3">{note}</p>}
        <div className="flex flex-wrap gap-2 mt-6"><Button variant="secondary" onClick={() => resend(sent.email)}>Resend email</Button><Link to="/login" onClick={() => setSent(null)}><Button variant="ghost">Back to log in</Button></Link></div></div>
      : <form onSubmit={submit} className="p-6 lg:p-10"><h1 className="text-3xl mb-1">{reg ? 'Create your account' : 'Welcome back'}</h1><p className="text-ink-soft mb-5">{reg ? 'Your name and email stay private.' : 'Log in to see your plan.'}</p>
        <GoogleButton onCred={google} /><p className="text-center text-xs text-ink-soft my-4">or use your email</p>
        {reg && field({ k: 'name', label: 'Full name', I: User })}{field({ k: 'email', label: 'Email address', type: 'email', I: Mail })}{field({ k: 'password', label: 'Password', type: 'password', I: Lock, eye: true })}
        {reg && <><div className="-mt-2 mb-4" aria-live="polite"><div className="flex gap-1">{[1, 2, 3, 4].map(i => <span key={i} className="h-1.5 flex-1 rounded-full" style={{ background: sc >= i ? col : 'var(--surface)' }} />)}</div>
          <p className="text-xs mt-1" style={{ color: f.password ? col : 'var(--text-soft)' }}>{f.password ? `Password strength: ${lbl}` : 'Use 8+ characters with upper and lower case, a number and a symbol.'}</p></div>
          {field({ k: 'confirm', label: 'Confirm password', type: 'password', I: Lock, eye: true })}
          <label className="flex gap-3 items-start text-sm mb-4"><input type="checkbox" checked={ok} onChange={e => setOk(e.target.checked)} className="w-5 h-5 mt-0.5 accent-[#2554E8]" /><span>I agree to the <Link className="text-primary font-semibold" to="/terms" target="_blank">Terms</Link> and <Link className="text-primary font-semibold" to="/privacy" target="_blank">Privacy Policy</Link>.</span></label></>}
        {err && <p role="alert" className="text-danger bg-danger-bg rounded-ctl p-3 mb-4 text-sm">{err}{err.includes('verify') && <button type="button" onClick={() => resend(f.email)} className="block font-semibold underline mt-1">Resend verification email</button>}</p>}
        {note && !sent && <p role="status" className="text-sm text-ok mb-3">{note}</p>}
        <Button variant="cta" type="submit" disabled={busy} className="w-full">{busy ? 'Please wait' : reg ? 'Create account' : 'Log in'}</Button>
        <p className="text-sm text-ink-soft mt-4">{reg ? 'Already have an account?' : 'New here?'} <Link className="text-primary font-semibold" to={reg ? '/login' : '/register'}>{reg ? 'Log in' : 'Create an account'}</Link></p></form>}</div></div>
}
