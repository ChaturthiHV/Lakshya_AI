import { useEffect, useState } from 'react'
import fullLogo from '../assets/logo-full.png'
import './splash.css'

// Opening screen: the logo and its description come in from blurred to sharp, then the screen fades away.
export function Splash() {
  const [phase, setPhase] = useState('in') // in -> out -> gone
  useEffect(() => {
    const quick = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const t1 = setTimeout(() => setPhase('out'), quick ? 700 : 2600)
    const t2 = setTimeout(() => setPhase('gone'), quick ? 1000 : 3200)
    return () => { clearTimeout(t1); clearTimeout(t2) }
  }, [])
  if (phase === 'gone') return null
  return (
    <div className={`lk-splash${phase === 'out' ? ' is-out' : ''}`} onClick={() => setPhase('gone')} role="presentation">
      <img className="lk-splash-logo" src={fullLogo} alt="Lakshya: Adaptive Platform for Academic Workloads & Career Roadmaps" />
    </div>
  )
}
