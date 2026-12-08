import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'

const FILTERS = [
  ['all', 'All'],
  ['subject', 'Subjects'],
  ['module', 'Modules'],
  ['skill', 'Skills'],
  ['company', 'On-campus companies'],
  ['goal', 'Career goals'],
  ['opportunity', 'Courses, projects & jobs'],
  ['note', 'Notes'],
  ['question', 'Questions'],
]
const LABELS = Object.fromEntries(FILTERS)

/** Top-bar search. Click it to browse options, type to narrow them, pick one to open it. */
export function GlobalSearch() {
  const navigate = useNavigate()
  const boxRef = useRef(null)
  const [open, setOpen] = useState(false)
  const [q, setQ] = useState('')
  const [type, setType] = useState('all')
  const [results, setResults] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [active, setActive] = useState(0)

  useEffect(() => {
    if (!open) return
    let stale = false // ignore answers that arrive after the text has changed
    setBusy(true)
    setResults([])
    setError('')
    const timer = setTimeout(async () => {
      try {
        const res = await api(`/api/student/academic/search?${new URLSearchParams({ q, type })}`)
        if (!stale) {
          setResults(res.results || [])
          setActive(0)
        }
      } catch (ex) {
        if (!stale) setError(ex.message)
      } finally {
        if (!stale) setBusy(false)
      }
    }, 250)
    return () => {
      stale = true
      clearTimeout(timer)
    }
  }, [q, type, open])

  useEffect(() => {
    const outside = (e) => !boxRef.current?.contains(e.target) && setOpen(false)
    document.addEventListener('mousedown', outside)
    return () => document.removeEventListener('mousedown', outside)
  }, [])

  useEffect(() => {
    boxRef.current?.querySelector('[data-active="true"]')?.scrollIntoView({ block: 'nearest' })
  }, [active])

  const pick = (item) => {
    if (!item) return
    setOpen(false)
    if (item.href) window.open(item.href, '_blank', 'noopener,noreferrer')
    else navigate(item.to)
  }

  const onKeyDown = (e) => {
    if (e.key === 'Escape') return setOpen(false)
    if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
      e.preventDefault()
      setOpen(true)
      const step = e.key === 'ArrowDown' ? 1 : -1
      setActive((i) => (results.length ? (i + step + results.length) % results.length : 0))
    }
    if (e.key === 'Enter') {
      e.preventDefault()
      pick(results[active])
    }
  }

  return (
    <div ref={boxRef} className="relative">
      <input
        className="search"
        type="text"
        placeholder="Search subjects, modules, skills, companies"
        aria-label="Search"
        value={q}
        onFocus={() => setOpen(true)}
        onClick={() => setOpen(true)}
        onChange={(e) => {
          setQ(e.target.value)
          setOpen(true)
        }}
        onKeyDown={onKeyDown}
      />
      {open && (
        <div
          className="card absolute right-0 mt-2 z-50 grid gap-2"
          style={{ width: 'min(440px, 90vw)', padding: 12 }}
        >
          <div className="flex flex-wrap gap-1">
            {FILTERS.map(([key, label]) => (
              <button
                key={key}
                type="button"
                className={`branch-pill ${type === key ? 'on' : ''}`}
                onClick={() => setType(key)}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="max-h-80 overflow-auto text-sm">
            {error && <div className="mut">{error}</div>}
            {busy && <div className="mut">Searching...</div>}
            {!busy && !error && !results.length && (
              <div className="mut">
                {!q && (type === 'note' || type === 'question') ? 'Type to search.' : 'Nothing found.'}
              </div>
            )}
            {results.map((r, i) => (
              <div key={`${r.type}-${r.id}`}>
                {type === 'all' && results[i - 1]?.type !== r.type && (
                  <div className="text-xs font-bold uppercase tracking-wide mut mt-2">{LABELS[r.type]}</div>
                )}
                <button
                  type="button"
                  data-active={i === active}
                  className="text-left w-full p-2 rounded-lg cursor-pointer"
                  style={{ background: i === active ? 'var(--bg)' : 'transparent' }}
                  onMouseEnter={() => setActive(i)}
                  onClick={() => pick(r)}
                >
                  <b className="block truncate">{r.title}</b>
                  <small className="mut block truncate">{r.subtitle}</small>
                </button>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
