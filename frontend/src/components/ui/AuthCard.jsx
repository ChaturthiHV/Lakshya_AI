import { Link } from 'react-router-dom'

// Shared shell for login and register: blue gradient page, white card, serif heading.
export default function AuthCard({ title, subtitle, children, footer }) {
  return (
    <main className="relative isolate grid min-h-[calc(100vh-6.75rem)] place-items-center overflow-hidden bg-gradient-to-b from-[#EEF2FA] via-[#F6F8FC] to-white px-5 py-10 font-ui">
      <div
        className="pointer-events-none absolute -left-32 top-10 -z-10 h-[360px] w-[520px] rounded-full bg-[#DCE3F4]/50 blur-3xl"
        aria-hidden="true"
      />
      <div className="w-full max-w-[440px] rounded-3xl border border-white bg-white/95 p-7 shadow-tile sm:p-9">
        <h1 className="font-serif text-[30px] font-bold leading-tight text-lk-navy">{title}</h1>
        <p className="mt-1.5 text-[14px] text-lk-navy/70">{subtitle}</p>
        {children}
        <p className="mt-6 text-center text-[13px] text-lk-navy/70">{footer}</p>
      </div>
      <Link to="/" className="mt-5 text-[12.5px] font-medium text-lk-btn hover:underline">
        ← Back to home
      </Link>
    </main>
  )
}
