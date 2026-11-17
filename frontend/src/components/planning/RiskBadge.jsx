import Badge from '../ui/Badge'

const TONES = { 'On Track': 'green', 'At Risk': 'amber', Critical: 'red' }

export default function RiskBadge({ status }) {
  if (!status) return null
  return (
    <Badge tone={TONES[status] || 'slate'} className="px-3 py-1 text-[12px]">
      {status}
    </Badge>
  )
}
