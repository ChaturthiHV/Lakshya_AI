import LevelBadge from '../student/LevelBadge'
import Badge from '../ui/Badge'
import Table from '../ui/Table'

const STATUS = { missing: ['red', 'Missing'], weak: ['amber', 'Weak'], ok: ['green', 'On target'] }

// items come in prerequisite order from the backend (feature 8) and may carry blocked_by (feature 10).
export default function GapTable({ items }) {
  const columns = [
    {
      key: 'name',
      label: 'Skill',
      render: (r) => (
        <span className="font-medium text-navy">
          {r.name}
          {r.high_priority && (
            <Badge tone="red" className="ml-2">
              High priority
            </Badge>
          )}
        </span>
      ),
    },
    { key: 'current_level', label: 'Your level', render: (r) => <LevelBadge level={r.current_level} /> },
    { key: 'target_level', label: 'Target', render: (r) => <LevelBadge level={r.target_level} /> },
    {
      key: 'status',
      label: 'Status',
      render: (r) => {
        const [tone, text] = STATUS[r.status] || ['slate', r.status]
        return <Badge tone={tone}>{text}</Badge>
      },
    },
    {
      key: 'blocked_by',
      label: 'Locked until',
      render: (r) =>
        r.blocked_by?.length ? (
          <span className="text-[12px] text-ink/70">{r.blocked_by.join(', ')}</span>
        ) : (
          '—'
        ),
    },
  ]
  return <Table columns={columns} rows={items} rowKey="skill_id" empty="No gaps to show." />
}
