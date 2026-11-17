// The five competency levels (feature 4). The backend may send 0-4 or a key.
export const LEVELS = {
  none: { label: 'Not Started', bg: '#F1F5F9', fg: '#64748B' },
  beginner: { label: 'Beginner', bg: '#FFF3D6', fg: '#B7791F' },
  developing: { label: 'Developing', bg: '#E3EEFD', fg: '#2F6FDB' },
  competent: { label: 'Competent', bg: '#D6F4E6', fg: '#0B8A5F' },
  proficient: { label: 'Proficient', bg: '#0E9F6E', fg: '#FFFFFF' },
}
const ORDER = Object.keys(LEVELS)

export function levelKey(level) {
  if (typeof level === 'number') return ORDER[level] || 'none'
  const k = String(level || '')
    .toLowerCase()
    .replace(/\s+/g, '')
  if (k === 'notstarted') return 'none'
  return LEVELS[k] ? k : 'none'
}

export default function LevelBadge({ level }) {
  const l = LEVELS[levelKey(level)]
  return (
    <span
      className="inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-semibold"
      style={{ background: l.bg, color: l.fg }}
    >
      {l.label}
    </span>
  )
}
