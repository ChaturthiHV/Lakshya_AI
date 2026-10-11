import PageHeader from '../components/PageHeader'
import { useEffect, useState } from 'react'
import { ReactFlow, Background, Controls, MiniMap } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { getGraph } from '../lib/api'
import { Card } from '../components/ui'
const STYLE = { done: ['#15803D', '#fff', '#15803D'], ready: ['#fff', '#0B1B3A', '#0F766E'], locked: ['#E2E8F0', '#8E9ABA', '#8E9ABA'] }
export default function Skills() {
  const [g, setG] = useState(null)
  useEffect(() => { getGraph().then(setG) }, [])
  if (!g) return <p className="text-ink-soft">Loading your skill graph.</p>
  const nodes = g.nodes.map(n => { const [bg, fg, bd] = STYLE[n.state]; return { id: n.id, position: { x: n.x, y: n.y }, data: { label: (n.state === 'locked' ? '🔒 ' : '') + n.label }, style: { background: bg, color: fg, border: `2px solid ${bd}`, borderRadius: 12, padding: 12, fontWeight: 600 } } })
  return <><PageHeader title="Skills" /><Card className="!p-0 overflow-hidden"><div className="h-[480px]" aria-label="Skill prerequisite graph">
    <ReactFlow nodes={nodes} edges={g.edges.map(e => ({ ...e, style: { stroke: '#A9BCF5' } }))} fitView><Background color="#D5DBEA" gap={20} /><Controls /><MiniMap /></ReactFlow></div></Card>
    <p className="text-sm text-ink-soft mt-2">Green is done, white is ready, grey with a lock is blocked until its prerequisite is done.</p></>
}
