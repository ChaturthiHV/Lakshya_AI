import { useMemo } from 'react'
import { Background, Controls, MarkerType, ReactFlow } from '@xyflow/react'
import '@xyflow/react/dist/style.css'
import { LEVELS, levelKey } from '../student/LevelBadge'

// Layered left-to-right layout: a node sits one column after its deepest prerequisite.
// The backend checks for cycles at import; the guard below only protects the UI.
function layout(nodes, edges) {
  const incoming = {}
  edges.forEach((e) => (incoming[e.to] ||= []).push(e.from))
  const depth = {}
  const visit = (id, seen = new Set()) => {
    if (depth[id] != null) return depth[id]
    if (seen.has(id)) return 0
    seen.add(id)
    depth[id] = Math.max(-1, ...(incoming[id] || []).map((p) => visit(p, seen))) + 1
    return depth[id]
  }
  nodes.forEach((n) => visit(n.id))
  const rows = {}
  return Object.fromEntries(
    nodes.map((n) => {
      const col = depth[n.id]
      rows[col] = (rows[col] ?? -1) + 1
      return [n.id, { x: col * 280, y: rows[col] * 100 }]
    }),
  )
}

export default function PrereqGraph({ graph }) {
  const { nodes, edges } = useMemo(() => {
    const pos = layout(graph.nodes, graph.edges)
    return {
      nodes: graph.nodes.map((n) => {
        const lv = LEVELS[levelKey(n.level)]
        const goal = n.type === 'goal'
        return {
          id: n.id,
          position: pos[n.id],
          data: { label: `${n.label}${goal ? '' : ` · ${lv.label}`}${n.locked ? ' (locked)' : ''}` },
          sourcePosition: 'right',
          targetPosition: 'left',
          style: {
            background: goal ? '#0B2F6B' : lv.bg,
            color: goal ? '#fff' : lv.fg,
            border:
              n.type === 'subject'
                ? '2px solid #0B2F6B'
                : n.locked
                  ? '2px dashed #94A3B8'
                  : '2px solid transparent',
            borderRadius: goal ? 999 : 12,
            padding: '10px 14px',
            fontSize: 12,
            fontWeight: 600,
            width: goal ? 170 : 210,
            textAlign: 'center',
            opacity: n.locked ? 0.7 : 1,
          },
        }
      }),
      edges: graph.edges.map((e) => ({
        id: `${e.from}-${e.to}`,
        source: e.from,
        target: e.to,
        animated: true,
        style: { stroke: '#0E9F6E', strokeWidth: 2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: '#0E9F6E' },
      })),
    }
  }, [graph])

  return (
    <>
      <div className="h-[540px] overflow-hidden rounded-2xl border border-brand-100 bg-mist shadow-card">
        <ReactFlow
          nodes={nodes}
          edges={edges}
          fitView
          fitViewOptions={{ padding: 0.15 }}
          nodesConnectable={false}
          proOptions={{ hideAttribution: true }}
        >
          <Background color="#CFE9DD" gap={22} />
          <Controls showInteractive={false} />
        </ReactFlow>
      </div>
      <ul className="mt-4 flex flex-wrap gap-3 text-[11.5px]">
        {Object.values(LEVELS).map((l) => (
          <li key={l.label} className="flex items-center gap-2 rounded-full bg-white px-3 py-1.5 shadow-soft">
            <span
              className="h-3 w-3 rounded-full"
              style={{ background: l.bg, outline: `1px solid ${l.fg}` }}
            />
            {l.label}
          </li>
        ))}
        <li className="flex items-center gap-2 rounded-full bg-white px-3 py-1.5 shadow-soft">
          <span className="h-3 w-3 rounded border-2 border-navy" /> VTU subject
        </li>
        <li className="flex items-center gap-2 rounded-full bg-white px-3 py-1.5 shadow-soft">
          <span className="h-3 w-3 rounded border-2 border-dashed border-slate-400" /> Locked
        </li>
      </ul>
    </>
  )
}
