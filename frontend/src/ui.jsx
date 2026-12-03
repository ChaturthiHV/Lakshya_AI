import { useApp } from './context/AppContext'

export function Empty({ t, d, children }) {
  return (
    <div className="card">
      <h3>{t}</h3>
      <p className="mut mt-1">{d}</p>
      {children && <div className="mt-3">{children}</div>}
    </div>
  )
}

export function Stat({ t, v, d, chip, chipTone = 'ok' }) {
  return (
    <div className="card lift">
      <div className="flex justify-between items-center gap-2">
        <h3 className="mb-0">{t}</h3>
        {chip && <span className={`chip ${chipTone}`}>{chip}</span>}
      </div>
      <div className="big my-2">{v}</div>
      {d && <p className="mut text-sm">{d}</p>}
    </div>
  )
}

export function Bar({ pct = 0, color = 'var(--ac)' }) {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0))
  return (
    <div className="bar">
      <i style={{ width: `${clamped}%`, '--c': color }} />
    </div>
  )
}

export function CleanText({ text, className = 'whitespace-pre-wrap text-sm leading-relaxed' }) {
  const lines = String(text || '').split('\n')
  return (
    <div className={className}>
      {lines.map((line, i) => {
        const cleanLine = line
          .replace(/^\s{0,3}#{1,6}\s+/, '')
          .replace(/^\s*[-*]\s+/, '• ')
          .replace(/`/g, '')
        const parts = cleanLine.split(/(\*\*.*?\*\*)/g)
        const isSectionHeader = /^\s*\d+\.\s+[A-Z]/.test(cleanLine)
        return (
          <div key={i} className={isSectionHeader ? 'font-bold mt-2 first:mt-0' : ''}>
            {parts.map((part, j) => {
              if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
                return <strong key={j}>{part.slice(2, -2)}</strong>
              }
              return <span key={j}>{part.replace(/(^|\s)\*([^*\n]+)\*(\s|$|[.,;:!?])/g, '$1$2$3')}</span>
            })}
            {cleanLine === '' && '\u00A0'}
          </div>
        )
      })}
    </div>
  )
}

export function AIBox({ text, source, label = 'AI-generated, please verify', targetType = 'ai_answer', targetId = null }) {
  const { reportIssue } = useApp()
  return (
    <div className="ai">
      <CleanText text={text} />
      <div className="flex flex-wrap items-center justify-between gap-2 mt-2 text-xs mut">
        <span>
          {label}
          {source ? ` · ${source}` : ''}
        </span>
        <button
          type="button"
          className="underline font-semibold"
          onClick={() => reportIssue(targetType, targetId, `Flagged AI output: ${String(text).slice(0, 80)}`)}
        >
          This is wrong (Report)
        </button>
      </div>
    </div>
  )
}

export function Modal({ open, onClose, title, children }) {
  if (!open) return null
  return (
    <div className="modal" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="card">
        <div className="flex justify-between items-center gap-3 mb-3">
          <h3 className="mb-0 text-xl">{title}</h3>
          <button type="button" className="btn g s" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Table({ cols, rows, act }) {
  return (
    <div className="card overflow-x-auto">
      <table>
        <thead>
          <tr>
            {cols.map((c) => (
              <th key={c[0]}>{c[0]}</th>
            ))}
            {act && <th />}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className={r.status === 'Hidden' ? 'hid' : ''}>
              {cols.map((c) => (
                <td key={c[0]}>{c[1](r)}</td>
              ))}
              {act && <td className="flex gap-2 justify-end flex-wrap">{act(r)}</td>}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
