import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'
import BuiltFor from '../../components/student/landing/BuiltFor'
import FeatureStrip from '../../components/student/landing/FeatureStrip'
import Hero from '../../components/student/landing/Hero'
import HowItWorks from '../../components/student/landing/HowItWorks'

export default function LandingPage() {
  const { hash } = useLocation()

  useEffect(() => {
    if (hash) document.getElementById(hash.slice(1))?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    else window.scrollTo({ top: 0 })
  }, [hash])

  return (
    <main className="relative isolate overflow-hidden font-ui bg-gradient-to-b from-[#EEF2FA] via-[#F6F8FC] to-white">
      <div
        className="pointer-events-none absolute -left-40 top-24 -z-10 h-[420px] w-[620px] rounded-full bg-[#DCE3F4]/50 blur-3xl"
        aria-hidden="true"
      />
      <Hero />
      <FeatureStrip />
      <HowItWorks />
      <BuiltFor />
      {/* blue wave behind the banner, as in the design */}
      <svg
        viewBox="0 0 1440 220"
        preserveAspectRatio="none"
        className="pointer-events-none absolute inset-x-0 bottom-0 -z-10 h-[190px] w-full"
        aria-hidden="true"
      >
        <defs>
          <linearGradient id="lk-wave" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0" stopColor="#25367A" />
            <stop offset="1" stopColor="#4A63B8" />
          </linearGradient>
        </defs>
        <path d="M0 110C220 40 470 70 720 120S1220 190 1440 60V220H0z" fill="url(#lk-wave)" opacity=".9" />
      </svg>
      <div className="h-14" />
    </main>
  )
}
