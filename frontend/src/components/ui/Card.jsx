export default function Card({ title, action, children, className = '' }) {
  return (
    <section
      className={`rounded-2xl border border-brand-100/80 bg-white p-5 shadow-tile transition-shadow duration-300 hover:shadow-card ${className}`}
    >
      {(title || action) && (
        <div className="mb-4 flex items-center justify-between gap-3 border-b border-brand-50 pb-3">
          {title && (
            <h2 className="flex items-center gap-2.5 text-[15px] font-semibold text-navy">
              <span
                className="h-5 w-1 rounded-full bg-gradient-to-b from-lk-blue to-lk-btn"
                aria-hidden="true"
              />
              {title}
            </h2>
          )}
          {action}
        </div>
      )}
      {children}
    </section>
  )
}
