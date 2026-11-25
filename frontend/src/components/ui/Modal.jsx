import { useEffect } from 'react'

const SIZES = { md: 'max-w-lg', lg: 'max-w-2xl', xl: 'max-w-4xl' }

// `open` defaults to true so callers that mount/unmount conditionally (e.g. ConsentModal) keep working.
// When open={false} nothing is rendered: previously the navy backdrop stayed on screen (the "blue screen").
export default function Modal({
  open = true,
  title,
  onClose,
  dismissible = true,
  size = 'md',
  children,
}) {
  useEffect(() => {
    if (!open || !dismissible) return undefined
    const onKey = (e) => e.key === 'Escape' && onClose?.()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open, dismissible, onClose])

  // Lock page scroll while a modal is showing.
  useEffect(() => {
    if (!open) return undefined
    const prev = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return () => {
      document.body.style.overflow = prev
    }
  }, [open])

  if (!open) return null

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
        className={`max-h-[90vh] w-full ${SIZES[size] || SIZES.md} overflow-y-auto rounded-3xl border-t-4 border-lk-blue bg-white p-6 shadow-2xl`}
      >
        <h2 className="font-serif text-xl font-bold text-navy">{title}</h2>
        <div className="mt-3">{children}</div>
      </div>
    </div>
  )
}
