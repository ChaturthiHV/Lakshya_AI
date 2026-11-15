export default function Card({ title, action, children, className = '' }) {
  return (
    <section className={`rounded-2xl border border-brand-100 bg-white p-5 shadow-soft ${className}`}>
      {(title || action) && (
        <div className="mb-3 flex items-center justify-between gap-3">
          {title && <h2 className="text-[15px] font-semibold text-navy">{title}</h2>}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}
