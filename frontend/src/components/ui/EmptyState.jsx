import Icon from './Icons'

// Shown whenever real data is missing. The app never fills gaps with sample rows.
export default function EmptyState({ icon = 'database', title, children, action }) {
  return (
    <div className="grid place-items-center rounded-2xl border border-dashed border-brand-100 bg-white px-6 py-12 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-brand-50 text-brand">
        <Icon name={icon} className="h-6 w-6" />
      </span>
      <h3 className="mt-3 text-[15px] font-semibold text-navy">{title}</h3>
      {children && <p className="mt-1 max-w-md text-[13px] leading-relaxed text-ink/65">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}
