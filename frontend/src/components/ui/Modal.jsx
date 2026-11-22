import { useEffect } from 'react'

export default function Modal({ title, onClose, dismissible = true, children }) {
  useEffect(() => {
    if (!dismissible) return undefined
    const onKey = (e) => e.key === 'Escape' && onClose?.()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [dismissible, onClose])

  return (
    <div
      className="fixed inset-0 z-[60] grid place-items-center bg-navy-900/50 p-4"
      onClick={dismissible ? onClose : undefined}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
        className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-3xl border-t-4 border-lk-blue bg-white p-6 shadow-2xl"
      >
        <h2 className="font-serif text-xl font-bold text-navy">{title}</h2>
        <div className="mt-3">{children}</div>
      </div>
    </div>
  )
}
