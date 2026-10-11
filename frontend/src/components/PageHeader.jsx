import { Route, Network, BookOpen, GraduationCap, FileSearch, MessageCircle, Upload } from 'lucide-react'
import { Rings } from './Brand'
const T = {
  Roadmap: ['from-[#7C3AED] to-[#2554E8]', Route, 'Your week, one step at a time', 'text-white'],
  Skills: ['from-[#0F766E] to-[#2554E8]', Network, 'Skills unlock in order', 'text-white'],
  Resources: ['from-[#F97316] to-[#EC4899]', BookOpen, 'Links, projects and courses', 'text-white'],
  Academics: ['from-[#16A34A] to-[#0F766E]', GraduationCap, 'Exams and attendance', 'text-white'],
  'JD Analyzer': ['from-[#EC4899] to-[#7C3AED]', FileSearch, 'See which skills a job needs', 'text-white'],
  Copilot: ['from-[#FFB400] to-[#FF9A5A]', MessageCircle, 'Ask about your plan', 'text-navy'],
  'Admin: CSV import': ['from-[#334155] to-[#2554E8]', Upload, 'Add subjects, skills and resources', 'text-white'] }
export default function PageHeader({ title }) {
  const [g, I, sub, tc] = T[title]
  return <div className={`relative overflow-hidden rounded-hero bg-gradient-to-r ${g} ${tc} px-6 py-5 mb-5 flex items-center gap-4`}>
    <Rings className="absolute -right-16 -top-24 opacity-20 w-64 h-64" /><span className="relative w-12 h-12 rounded-xl bg-white/25 grid place-items-center shrink-0"><I size={26} /></span>
    <div className="relative"><h1 className="text-2xl lg:text-3xl">{title.replace('Admin: ', '')}</h1><p className="text-sm opacity-90">{sub}</p></div></div>
}
