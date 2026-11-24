import Button from '../ui/Button'

// A closing bar for a page: what to do next, and why. Keeps the student moving along the journey
// (set up -> semester -> skills -> plan -> learn) instead of hunting through the menu.
export default function NextStep({ to, label, children }) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-brand-100 bg-brand-50/60 px-5 py-4">
      <p className="min-w-0 flex-1 text-[13px] text-ink/75">
        <span className="font-semibold text-navy">Next step. </span>
        {children}
      </p>
      <Button to={to} size="sm">
        {label} →
      </Button>
    </div>
  )
}
