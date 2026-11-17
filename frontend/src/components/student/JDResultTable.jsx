import { useState } from 'react'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import Table from '../ui/Table'

// Student reviews and edits the skills Gemini + RapidFuzz found (feature 83) before saving.
export default function JDResultTable({ rows, catalog = [], onChange }) {
  const [pick, setPick] = useState('')
  const update = (id, patch) => onChange(rows.map((r) => (r.skill_id === id ? { ...r, ...patch } : r)))
  const remove = (id) => onChange(rows.filter((r) => r.skill_id !== id))
  const available = catalog.filter((c) => !rows.some((r) => r.skill_id === c.skill_id))

  function add() {
    const s = available.find((c) => c.skill_id === pick)
    if (!s) return
    onChange([
      ...rows,
      { skill_id: s.skill_id, name: s.name, matched: true, score: null, importance: 'good', added: true },
    ])
    setPick('')
  }

  const columns = [
    {
      key: 'name',
      label: 'Skill',
      render: (r) => (
        <span>
          {r.name}
          {r.added && (
            <Badge tone="blue" className="ml-2">
              added by you
            </Badge>
          )}
        </span>
      ),
    },
    { key: 'score', label: 'Match', render: (r) => (r.score == null ? '—' : `${Math.round(r.score)}%`) },
    {
      key: 'importance',
      label: 'Importance',
      render: (r) => (
        <select
          aria-label={`Importance of ${r.name}`}
          value={r.importance}
          onChange={(e) => update(r.skill_id, { importance: e.target.value })}
          className="rounded-lg border border-slate-200 px-2 py-1 text-[12px]"
        >
          <option value="must">Must have</option>
          <option value="good">Good to have</option>
        </select>
      ),
    },
    {
      key: 'x',
      label: '',
      render: (r) => (
        <Button variant="ghost" size="sm" onClick={() => remove(r.skill_id)}>
          Remove
        </Button>
      ),
    },
  ]

  return (
    <div className="space-y-3">
      <Table columns={columns} rows={rows} rowKey="skill_id" empty="No skills matched. Add them below." />
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="Add a skill"
          value={pick}
          onChange={(e) => setPick(e.target.value)}
          className="rounded-xl border border-slate-200 px-3 py-2 text-[13px]"
        >
          <option value="">Add a skill…</option>
          {available.map((c) => (
            <option key={c.skill_id} value={c.skill_id}>
              {c.name}
            </option>
          ))}
        </select>
        <Button variant="outline" size="sm" disabled={!pick} onClick={add}>
          Add
        </Button>
      </div>
    </div>
  )
}
