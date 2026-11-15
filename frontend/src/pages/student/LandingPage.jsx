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
    <main>
      <Hero />
      <FeatureStrip />
      <HowItWorks />
      <BuiltFor />
      <div className="h-12" />
    </main>
  )
}
