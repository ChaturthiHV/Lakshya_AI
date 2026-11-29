import { useEffect, useState, useMemo } from 'react'
import ReactFlow, { Background, Controls } from 'reactflow'
import 'reactflow/dist/style.css'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, Empty, Modal } from '../ui'

export function SkillsPage() {
  const { user, toast } = useApp()
  const [data, setData] = useState(null)
  const [claims, setClaims] = useState({})
  const [quiz, setQuiz] = useState(null)
  const [quizAns, setQuizAns] = useState({})
  const [quizResult, setQuizResult] = useState(null)

  const load = async () => {
    if (!user) return
    const res = await api('/api/student/career/skills')
    setData(res)
    const init = {}
    res.skills.forEach((s) => {
      init[s.id] = s.claimed_level
    })
    setClaims(init)
  }

  useEffect(() => {
    load()
  }, [user])

  const { nodes, edges } = useMemo(() => {
    if (!data?.prerequisite_graph) return { nodes: [], edges: [] }
    const g = data.prerequisite_graph
    return {
      nodes: g.nodes.map((n) => ({
        id: String(n.id),
        position: { x: n.x, y: n.y },
        data: { label: `${n.locked ? 'Locked: ' : ''}${n.name} (L${n.level})` },
        style: {
          border: `2px ${n.locked ? 'dashed' : 'solid'} #0e1a4f`,
          borderRadius: 6,
          fontWeight: 600,
          background: n.locked ? '#e6eefb' : '#ffffff',
          color: '#0e1a4f',
          width: 175,
        },
      })),
      edges: g.edges.map((e) => ({
        id: `${e.source}-${e.target}`,
        source: String(e.source),
        target: String(e.target),
        animated: true,
      })),
    }
  }, [data])

  const saveClaims = async () => {
    await api('/api/student/career/skills/claims', { method: 'PUT', body: { claims } })
    toast('Claimed skill levels saved')
    load()
  }

  const startDiagnostic = async (skillId) => {
    setQuizResult(null)
    setQuizAns({})
    const q = await api(`/api/student/career/diagnostic/${skillId}`)
    if (!q.questions.length) {
      toast('No published diagnostic questions for this skill yet.')
      return
    }
    setQuiz(q)
  }

  const submitDiagnostic = async () => {
    const res = await api('/api/student/career/diagnostic/submit', {
      method: 'POST',
      body: { skill_id: quiz.skill_id, answers: quizAns },
    })
    setQuizResult(res)
    toast(`Verified level updated to ${res.verified_label}`)
    load()
  }

  if (!user) return <Empty t="Skills & gap" d="Sign in to rate your skills, take the diagnostic quiz, and view your prerequisite graph." />
  if (!data) return <div className="card">Loading skill profile...</div>

  return (
    <div className="grid gap-6">
      <div className="grid g2">
        <div className="card">
          <h3>Claimed vs verified skills</h3>
          {data.skills.map((s) => (
            <div key={s.id} className="mb-4">
              <div className="flex justify-between items-center gap-2 flex-wrap text-sm">
                <b>{s.name}</b>
                <small className="mut">
                  You said {s.claimed_label} · quiz says {s.verified_label}
                </small>
              </div>
              <div className="grid gap-1 my-1">
                <Bar pct={(s.claimed_level / 5) * 100} color="var(--ac2)" />
                <Bar pct={((s.verified_level || 0) / 5) * 100} color="var(--ac)" />
              </div>
              <div className="flex items-center gap-2 mt-1 flex-wrap">
                <select
                  className="w-auto text-xs"
                  value={claims[s.id] ?? 0}
                  onChange={(e) => setClaims({ ...claims, [s.id]: Number(e.target.value) })}
                >
                  <option value={0}>Not started</option>
                  {data.levels.map((lvl, idx) => (
                    <option key={lvl} value={idx + 1}>
                      {lvl}
                    </option>
                  ))}
                </select>
                <button type="button" className="btn s g" onClick={() => startDiagnostic(s.id)}>
                  Take diagnostic quiz
                </button>
                {s.suggested_from_subjects && (
                  <span className="chip ok text-xs">Suggested L{s.suggested_from_subjects} from subjects</span>
                )}
              </div>
            </div>
          ))}
          <button type="button" className="btn" onClick={saveClaims}>
            Save claimed levels
          </button>
        </div>

        <div className="grid gap-6 content-start">
          <div className="card">
            <h3>Goal skill gap {data.goal_gap ? `· ${data.goal_gap.goal_name}` : ''}</h3>
            {!data.goal_gap && <p className="mut text-sm">Pick a career goal in your profile to see required skill levels.</p>}
            {data.goal_gap && !data.goal_gap.gaps.length && (
              <p className="text-sm font-semibold text-[var(--ok)]">No gaps! You meet every required level for {data.goal_gap.goal_name}.</p>
            )}
            {data.goal_gap?.gaps.map((g) => (
              <div key={g.skill_id} className="p-2 border-2 border-[var(--bd)] rounded-lg mb-2 bg-[var(--bg)]">
                <div className="flex justify-between items-center">
                  <b>{g.skill_name}</b>
                  <span className="chip bad">
                    L{g.current_level} / L{g.required_level} needed
                  </span>
                </div>
                <small className="mut block mt-1">{g.why_matters}</small>
              </div>
            ))}
          </div>

          <div className="card h-[360px]">
            <h3>Prerequisite graph</h3>
            <div className="h-[270px] border border-[var(--ln)] rounded-lg">
              <ReactFlow
                nodes={nodes}
                edges={edges}
                fitView
                nodesDraggable={false}
                onNodeClick={(_, node) => {
                  const found = data.prerequisite_graph.nodes.find((x) => String(x.id) === node.id)
                  if (found?.locked) {
                    toast(`Locked: learn ${found.missing_prerequisites.map((m) => m.name).join(', ')} first`)
                  } else if (found) {
                    toast(`${found.name}: Open & ready to learn`)
                  }
                }}
              >
                <Background />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>
            <small className="mut">Locked skills open after completing their prerequisites. Tap any node.</small>
          </div>
        </div>
      </div>

      <Modal open={!!quiz} onClose={() => setQuiz(null)} title={quiz ? `${quiz.skill_name} Diagnostic Quiz` : ''}>
        {quiz && (
          <div className="grid gap-3">
            {quiz.questions.map((q) => (
              <div key={q.id} className="p-3 border-2 border-[var(--bd)] rounded-lg bg-[var(--bg)] grid gap-2">
                <div className="font-semibold text-sm">
                  L{q.level} · {q.prompt}
                </div>
                {q.q_type === 'mcq' ? (
                  q.options.map((opt) => (
                    <label key={opt} className="flex items-center gap-2 text-sm">
                      <input
                        type="radio"
                        name={`dq-${q.id}`}
                        className="w-4 h-4"
                        checked={quizAns[q.id] === opt}
                        onChange={() => setQuizAns({ ...quizAns, [q.id]: opt })}
                      />
                      {opt}
                    </label>
                  ))
                ) : (
                  <textarea
                    rows={3}
                    placeholder="Write your answer..."
                    value={quizAns[q.id] || ''}
                    onChange={(e) => setQuizAns({ ...quizAns, [q.id]: e.target.value })}
                  />
                )}
              </div>
            ))}
            <button type="button" className="btn" onClick={submitDiagnostic}>
              Grade & verify skill level
            </button>
            {quizResult && (
              <div className="ai text-sm">
                <b>
                  Verified Level: {quizResult.verified_label} ({quizResult.correct}/{quizResult.total})
                </b>
                {quizResult.feedback.map((f) => (
                  <div key={f.question_id} className="mt-1">
                    {f.correct ? '✓' : '✗'} {f.feedback}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}
