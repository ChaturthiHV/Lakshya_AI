import { useState } from 'react'

// Multi-select made of toggle chips. `options` is [{ id, label }]. `max` limits how many can be picked.
// With `allowCustom`, the student can type their own entry (used for interests); custom entries use
// their text as the id.
export default function ChipPicker({ options, value, onChange, max, allowCustom = false, placeholder = 'Add your own' }) {
  const [draft, setDraft] = useState('')
  const atMax = max != null && value.length >= max
  const known = new Set(options.map((o) => o.id))
  const custom = value.filter((id) => !known.has(id)).map((id) => ({ id, label: id }))
  const all = [...options, ...custom]

  const toggle = (id) => {
    if (value.includes(id)) onChange(value.filter((x) => x !== id))
    else if (!atMax) onChange([...value, id])
  }

  const addCustom = () => {
    const t = draft.trim().replace(/\s+/g, ' ').slice(0, 60)
    if (t && !value.some((x) => x.toLowerCase() === t.toLowerCase()) && !atMax) onChange([...value, t])
    setDraft('')
  }

  return (
    <div>
      <ul className="flex max-h-64 flex-wrap gap-2 overflow-y-auto pr-1">
        {all.map((o) => {
          const on = value.includes(o.id)
          return (
            <li key={o.id}>
              <button
                type="button"
                aria-pressed={on}
                disabled={!on && atMax}
                onClick={() => toggle(o.id)}
                className={`rounded-full border px-3 py-1.5 text-[13px] font-medium transition disabled:cursor-not-allowed disabled:opacity-40 ${
                  on ? 'border-lk-btn bg-brand-100 text-lk-btn' : 'border-brand-100 bg-white text-navy hover:bg-brand-50'
                }`}
              >
                {on ? '✓ ' : ''}
                {o.label}
              </button>
            </li>
          )
        })}
      </ul>
      {allowCustom && (
        <div className="mt-3 flex gap-2">
          <input
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter') {
                e.preventDefault()
                addCustom()
              }
            }}
            placeholder={placeholder}
            aria-label={placeholder}
            className="w-full rounded-xl border border-brand-100 bg-brand-50/40 px-3 py-2 text-[13px] outline-none focus:border-lk-blue"
          />
          <button type="button" onClick={addCustom} className="rounded-xl border border-brand-100 px-3 text-[13px] font-semibold text-navy hover:bg-brand-50">
            Add
          </button>
        </div>
      )}
      <p className="mt-2 text-[12px] text-ink/55">
        {value.length} selected{max != null ? ` of ${max} allowed` : ''}
      </p>
    </div>
  )
}

// Suggested interests; students can add their own too.
export const INTEREST_OPTIONS = [
  'Artificial Intelligence', 'Machine Learning', 'Data Science', 'Web Development', 'App Development',
  'Cyber Security', 'Cloud Computing', 'DevOps', 'Embedded Systems', 'IoT', 'Robotics', 'VLSI',
  'Competitive Programming', 'Open Source', 'Game Development', 'Blockchain', 'Product Management', 'Research',
].map((x) => ({ id: x, label: x }))
