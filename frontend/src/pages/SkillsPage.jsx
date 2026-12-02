import { useEffect, useState, useMemo } from 'react'
import ReactFlow, { Background, Controls, MarkerType } from 'reactflow'
import 'reactflow/dist/style.css'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { QuizRunner } from '../components/QuizRunner'
import { Bar, Empty, Modal } from '../ui'

export function SkillsPage() {
  const { user, meta, refreshMe, toast } = useApp()
  const [data, setData] = useState(null)
  const [tab, setTab] = useState(0) // 0: My Skills & Quiz, 1: Career Goals & Gaps, 2: Roadmap & Graph, 3: Quiz History
  const [skillQuery, setSkillQuery] = useState('')
  const [skillCategory, setSkillCategory] = useState('ALL')
  const [goalQuery, setGoalQuery] = useState('')
  const [selectedSkills, setSelectedSkills] = useState([])
  const [selectedGoals, setSelectedGoals] = useState([])

  // 30-Question Skill Diagnostic Quiz
  const [quizCount, setQuizCount] = useState(30)
  const [quiz, setQuiz] = useState(null)
  const [quizAns, setQuizAns] = useState({})
  const [quizResult, setQuizResult] = useState(null)
  const [quizBusy, setQuizBusy] = useState(false)

  const [selectedNode, setSelectedNode] = useState(null)
  const [skillHistory, setSkillHistory] = useState([])

  // Student suggest new skill / career goal (pending admin approval)
  const [addSkillOpen, setAddSkillOpen] = useState(false)
  const [newSkill, setNewSkill] = useState({ name: '', category: 'Technical' })
  const [addGoalOpen, setAddGoalOpen] = useState(false)
  const [newGoal, setNewGoal] = useState({ name: '', description: '', skill_ids: [] })

  const load = async () => {
    if (!user) return
    const [res, hist] = await Promise.all([
      api('/api/student/career/skills'),
      api('/api/student/history?quiz_type=skill_diagnostic&limit=30').catch(() => ({ quiz_history: [] })),
    ])
    setData(res)
    setSelectedSkills((res.skills || []).filter((s) => s.is_known).map((s) => s.id))
    setSelectedGoals(res.selected_goal_ids || [])
    setSkillHistory(hist.quiz_history || [])
  }

  useEffect(() => {
    load()
  }, [user])

  const categories = useMemo(() => {
    const cats = new Set((data?.skills || []).map((s) => s.category || 'Technical'))
    return ['ALL', ...Array.from(cats).sort()]
  }, [data])

  const filteredSkills = useMemo(() => {
    const q = skillQuery.trim().toLowerCase()
    const list = (data?.skills || []).filter(
      (s) => skillCategory === 'ALL' || (s.category || 'Technical') === skillCategory
    )
    if (!q) return list.slice(0, 60)
    return list.filter((s) => s.name.toLowerCase().includes(q) || s.category.toLowerCase().includes(q)).slice(0, 80)
  }, [data, skillQuery, skillCategory])

  const knownSkillRows = useMemo(() => {
    const setIds = new Set(selectedSkills)
    return (data?.skills || []).filter((s) => setIds.has(s.id))
  }, [data, selectedSkills])

  const filteredGoals = useMemo(() => {
    const q = goalQuery.trim().toLowerCase()
    const list = meta.goals || []
    if (!q) return list
    return list.filter((g) => g.name.toLowerCase().includes(q) || (g.description || '').toLowerCase().includes(q))
  }, [meta.goals, goalQuery])

  const { nodes, edges } = useMemo(() => {
    if (!data?.prerequisite_graph) return { nodes: [], edges: [] }
    const g = data.prerequisite_graph
    return {
      nodes: g.nodes.map((n) => {
        const isKnown = n.status === 'known'
        const isReady = n.status === 'ready'
        const bg = isKnown ? '#d9f7ea' : isReady ? '#fff4cc' : '#fde8ee'
        const borderColor = isKnown ? '#00a86b' : isReady ? '#0e1a4f' : '#f0436a'
        const prefix = isKnown ? '✓ ' : isReady ? '→ ' : '🔒 '
        const suffix = isKnown ? ` (${n.tier})` : isReady ? ' (Next)' : ''
        return {
          id: String(n.id),
          position: { x: n.x, y: n.y },
          data: { label: `${prefix}${n.name}${suffix}` },
          style: {
            border: `2px ${n.locked ? 'dashed' : 'solid'} ${borderColor}`,
            borderRadius: 8,
            fontWeight: 700,
            fontSize: 12,
            background: bg,
            color: '#0e1a4f',
            width: 205,
            padding: '8px 10px',
            boxShadow: n.in_goal ? '3px 3px 0 #0e1a4f' : 'none',
          },
        }
      }),
      edges: g.edges.map((e) => ({
        id: `${e.source}-${e.target}`,
        source: String(e.source),
        target: String(e.target),
        animated: true,
        style: { stroke: '#2f4bff', strokeWidth: 2 },
        markerEnd: { type: MarkerType.ArrowClosed, color: '#2f4bff' },
      })),
    }
  }, [data])

  const toggleSkill = async (skillId) => {
    const next = selectedSkills.includes(skillId)
      ? selectedSkills.filter((id) => id !== skillId)
      : [...selectedSkills, skillId]
    setSelectedSkills(next)
    await api('/api/student/career/skills/known', { method: 'PUT', body: { skill_ids: next } })
    toast('Known skills updated')
    await load()
  }

  const toggleGoal = async (goalId) => {
    const next = selectedGoals.includes(goalId)
      ? selectedGoals.filter((id) => id !== goalId)
      : [...selectedGoals, goalId]
    setSelectedGoals(next)
    await api('/api/auth/profile', { method: 'PUT', body: { career_goal_ids: next } })
    await refreshMe()
    toast('Career goals updated')
    await load()
  }

  const startDiagnostic = async (skillId, refresh = false, count = quizCount) => {
    setQuizBusy(true)
    setQuizResult(null)
    setQuizAns({})
    setTab(0)
    try {
      const q = await api(`/api/student/career/diagnostic/${skillId}?count=${count}&refresh=${refresh}`)
      setQuiz(q)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const submitDiagnostic = async () => {
    if (!quiz) return
    setQuizBusy(true)
    try {
      const res = await api('/api/student/career/diagnostic/submit', {
        method: 'POST',
        body: { skill_id: quiz.skill_id, attempt_id: quiz.attempt_id, answers: quizAns },
      })
      setQuizResult(res)
      toast(`${quiz.skill_name}: Ranked ${res.verified_tier}!`)
      await load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const submitSuggestSkill = async (e) => {
    e.preventDefault()
    if (!newSkill.name.trim()) return
    try {
      const res = await api('/api/student/career/skills/suggest', {
        method: 'POST',
        body: newSkill,
      })
      toast(res.message)
      setNewSkill({ name: '', category: 'Technical' })
      setAddSkillOpen(false)
      await load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const submitSuggestGoal = async (e) => {
    e.preventDefault()
    if (!newGoal.name.trim()) return
    try {
      const res = await api('/api/student/career/goals/suggest', {
        method: 'POST',
        body: newGoal,
      })
      toast(res.message)
      setNewGoal({ name: '', description: '', skill_ids: [] })
      setAddGoalOpen(false)
      await load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  if (!user) return <Empty t="Skills & gap" d="Sign in to select skills you know, take 30-question level quizzes, and view career gaps." />
  if (!data) return <div className="card">Loading skill profile...</div>

  const pendingSkills = data.pending_requests?.skills || []
  const pendingGoals = data.pending_requests?.goals || []

  // Focused Quiz View (when taking a skill assessment, keep it spacious and distraction-free)
  if (quiz) {
    return (
      <div className="grid gap-5">
        <div className="card grid gap-4">
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-3 flex-wrap">
              <button
                type="button"
                className="btn s g"
                onClick={() => {
                  setQuiz(null)
                  setQuizResult(null)
                }}
              >
                ← Back to Skills
              </button>
              <div>
                <h2 className="mb-0 text-2xl">{quiz.skill_name} Level Assessment</h2>
                <small className="mut">
                  AI-generated quiz up to 30 questions to verify whether you are Beginner, Intermediate, or Advanced.
                </small>
              </div>
            </div>
          </div>

          <QuizRunner
            quiz={quiz}
            answers={quizAns}
            setAnswers={setQuizAns}
            result={quizResult}
            busy={quizBusy}
            questionCount={quizCount}
            onChangeCount={(n) => {
              setQuizCount(n)
              startDiagnostic(quiz.skill_id, true, n)
            }}
            onRefresh={() => startDiagnostic(quiz.skill_id, true, quizCount)}
            onSubmit={submitDiagnostic}
            onClose={() => {
              setQuiz(null)
              setQuizResult(null)
            }}
            submitLabel="Rank My Level"
          />
        </div>
      </div>
    )
  }

  return (
    <div className="grid gap-6">
      {/* Clean 4-Tab Flow */}
      <div className="tabs mb-0">
        {[
          `1. My Skills & 30-Q Quiz (${knownSkillRows.length})`,
          `2. Career Goals & Gaps (${selectedGoals.length})`,
          '3. Learning Path & Graph',
          `4. Skill Quiz History (${skillHistory.length})`,
        ].map((lbl, idx) => (
          <button key={lbl} type="button" className={tab === idx ? 'on' : ''} onClick={() => setTab(idx)}>
            {lbl}
          </button>
        ))}
      </div>

      {/* TAB 0: Skills You Know + Add Skill + AI 30-Question Ranking Quiz */}
      {tab === 0 && (
        <div className="grid gap-5">
          <div className="card">
            <div className="flex items-center justify-between gap-3 mb-2 flex-wrap">
              <div>
                <h3 className="mb-0">Skills you know ({knownSkillRows.length})</h3>
                <small className="mut">
                  Select skills you know, then take an AI quiz (up to 30 questions) to get ranked Beginner, Intermediate, or Advanced.
                </small>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <select
                  className="w-auto text-xs"
                  value={quizCount}
                  onChange={(e) => setQuizCount(Number(e.target.value))}
                >
                  <option value={10}>10 Questions</option>
                  <option value={20}>20 Questions</option>
                  <option value={30}>30 Questions (Recommended)</option>
                </select>
                <button type="button" className="btn s" onClick={() => setAddSkillOpen(true)}>
                  + Add Skill
                </button>
              </div>
            </div>

            <div className="grid sm:grid-cols-[1fr_220px] gap-3 my-3">
              <input
                type="text"
                placeholder="Search all skills (e.g. Python, SQL, React, Java)..."
                value={skillQuery}
                onChange={(e) => setSkillQuery(e.target.value)}
              />
              <select value={skillCategory} onChange={(e) => setSkillCategory(e.target.value)}>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c === 'ALL' ? 'All categories' : c}
                  </option>
                ))}
              </select>
            </div>

            <div className="pill-box mb-4">
              {filteredSkills.map((s) => {
                const active = selectedSkills.includes(s.id)
                return (
                  <button
                    key={s.id}
                    type="button"
                    className={`branch-pill ${active ? 'on' : ''}`}
                    onClick={() => toggleSkill(s.id)}
                  >
                    {active ? '✓ ' : '+ '}
                    {s.name}
                  </button>
                )
              })}
              {!filteredSkills.length && <span className="mut text-xs">No skills match your search.</span>}
            </div>

            {pendingSkills.length > 0 && (
              <div className="ai text-xs mb-4 mt-0">
                <b>Pending admin approval (skills):</b>{' '}
                {pendingSkills.map((s) => `${s.name} (${s.category})`).join(', ')} — once admin accepts, all students will see them.
              </div>
            )}

            {!knownSkillRows.length ? (
              <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
                No known skills selected yet. Tap any skill above to add it and take its {quizCount}-question level quiz.
              </div>
            ) : (
              <div className="grid md:grid-cols-2 gap-3">
                {knownSkillRows.map((s) => {
                  const tierChip =
                    s.verified_tier === 'Advanced' ? 'ok' : s.verified_tier === 'Intermediate' ? 'warn' : ''
                  return (
                    <div key={s.id} className="clean-row">
                      <div className="flex-1 min-w-[160px] grid gap-1.5">
                        <div className="flex items-center gap-2 flex-wrap">
                          <b>{s.name}</b>
                          <span className={`clean-chip ${tierChip}`}>
                            {s.verified_level ? s.verified_tier : 'Beginner (Untested)'}
                          </span>
                        </div>
                        <Bar pct={(s.effective_level / 5) * 100} color={s.verified_level ? 'var(--ac)' : 'var(--ac2)'} />
                      </div>
                      <div className="flex gap-2 flex-wrap">
                        <button
                          type="button"
                          className="btn s"
                          disabled={quizBusy}
                          onClick={() => startDiagnostic(s.id, Boolean(s.verified_level), quizCount)}
                        >
                          {s.verified_level ? `Retake (${quizCount}Q)` : `Take ${quizCount}-Q Quiz`}
                        </button>
                        <button type="button" className="btn s g" onClick={() => toggleSkill(s.id)}>
                          Remove
                        </button>
                      </div>
                    </div>
                  )
                })}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 1: Career Goals & Skill Gaps */}
      {tab === 1 && (
        <div className="card">
          <div className="flex items-center justify-between gap-3 mb-2 flex-wrap">
            <div>
              <h3 className="mb-0">Your career goals ({selectedGoals.length})</h3>
              <small className="mut">
                Select career goals to see which skills you already know (with your verified tier) and which new skills you need to learn.
              </small>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <span className="clean-chip car">Multi-goal</span>
              <button type="button" className="btn s" onClick={() => setAddGoalOpen(true)}>
                + Add Career Goal
              </button>
            </div>
          </div>

          <input
            type="text"
            className="my-3"
            placeholder="Search career goals (e.g. Data Analyst, Full Stack, Machine Learning)..."
            value={goalQuery}
            onChange={(e) => setGoalQuery(e.target.value)}
          />

          <div className="pill-box mb-4">
            {filteredGoals.map((g) => {
              const active = selectedGoals.includes(g.id)
              return (
                <button
                  key={g.id}
                  type="button"
                  className={`branch-pill ${active ? 'on' : ''}`}
                  onClick={() => toggleGoal(g.id)}
                >
                  {active ? '✓ ' : '+ '}
                  {g.name}
                </button>
              )
            })}
          </div>

          {pendingGoals.length > 0 && (
            <div className="ai text-xs mb-4 mt-0">
              <b>Pending admin approval (career goals):</b>{' '}
              {pendingGoals.map((g) => g.name).join(', ')} — once admin accepts, all students can select them.
            </div>
          )}

          {!data.goal_gaps?.length ? (
            <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
              Pick one or more career goals above to see Skills I know and Skills I need to learn.
            </div>
          ) : (
            <div className="grid lg:grid-cols-2 gap-4 items-start">
              {data.goal_gaps.map((gg) => {
                const knowList = gg.skills_i_know || gg.known_skills || []
                const learnList = gg.skills_to_learn || gg.missing_skills || []
                return (
                  <div key={gg.goal_id} className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)] grid gap-3">
                    <div className="flex items-start justify-between gap-2 flex-wrap">
                      <div>
                        <b className="text-base">{gg.goal_name}</b>
                        <div className="mut text-xs">
                          {knowList.length} known · {learnList.length} new to learn
                        </div>
                      </div>
                      <span className={`clean-chip ${learnList.length === 0 ? 'ok' : 'warn'}`}>
                        {learnList.length === 0 ? 'All skills known' : `${learnList.length} to learn`}
                      </span>
                    </div>

                    <Bar pct={gg.readiness_pct} color="var(--ok)" />

                    <div className="grid gap-2">
                      <div className="text-xs font-bold uppercase tracking-wide mut">
                        Skills I know ({knowList.length})
                      </div>
                      {!knowList.length ? (
                        <div className="text-xs mut">No skills from this goal marked as known yet.</div>
                      ) : (
                        <div className="grid gap-1.5">
                          {knowList.map((sk) => {
                            const tierTone =
                              sk.current_tier === 'Advanced' ? 'ok' : sk.current_tier === 'Intermediate' ? 'warn' : ''
                            return (
                              <div
                                key={sk.skill_id}
                                className="flex items-center justify-between gap-2 flex-wrap text-xs p-2.5 rounded-lg border border-[var(--ln)] bg-[var(--pa)]"
                              >
                                <div className="flex items-center gap-2 flex-wrap">
                                  <b className="text-sm">{sk.skill_name}</b>
                                  <span className={`clean-chip ${tierTone}`}>{sk.current_tier}</span>
                                </div>
                                <button
                                  type="button"
                                  className="btn s g"
                                  onClick={() => startDiagnostic(sk.skill_id, Boolean(sk.verified_level), quizCount)}
                                >
                                  {sk.verified_level ? 'Retake Quiz' : `Take ${quizCount}-Q Quiz`}
                                </button>
                              </div>
                            )
                          })}
                        </div>
                      )}
                    </div>

                    <div className="grid gap-2 pt-2 border-t border-dashed border-[var(--ln)]">
                      <div className="text-xs font-bold uppercase tracking-wide mut">
                        Skills I need to learn ({learnList.length})
                      </div>
                      {!learnList.length ? (
                        <div className="text-xs font-semibold" style={{ color: 'var(--ok)' }}>
                          You already know every skill listed for {gg.goal_name}!
                        </div>
                      ) : (
                        <div className="flex flex-wrap gap-2">
                          {learnList.map((sk) => (
                            <span key={sk.skill_id} className="clean-chip bad">
                              {sk.skill_name}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* TAB 2: Prerequisite Graph & Learning Roadmap */}
      {tab === 2 && (
        <div className="grid gap-6">
          <div className="card">
            <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
              <div>
                <h3 className="mb-0">Prerequisite graph</h3>
                <small className="mut">
                  {data.learning_roadmap?.is_starter_preview
                    ? 'Starter preview — select your skills or career goals to map your personal learning path.'
                    : 'Maps the skills you know, prerequisites, and skills to learn in order. Click any node to view topics.'}
                </small>
              </div>
              <div className="flex flex-wrap gap-2">
                <span className="clean-chip ok">✓ Known ({data.learning_roadmap?.summary?.known_count ?? 0})</span>
                <span className="clean-chip warn">→ Ready Next ({data.learning_roadmap?.summary?.ready_next_count ?? 0})</span>
                <span className="clean-chip bad">🔒 Needs Prereq ({data.learning_roadmap?.summary?.locked_count ?? 0})</span>
              </div>
            </div>

            <div className="h-[420px] border-2 border-[var(--bd)] rounded-lg bg-[var(--bg)]">
              <ReactFlow
                nodes={nodes}
                edges={edges}
                fitView
                nodesDraggable={false}
                onNodeClick={(_, node) => {
                  const found = data.prerequisite_graph.nodes.find((x) => String(x.id) === node.id)
                  if (found) {
                    setSelectedNode(found)
                    if (found.locked) {
                      toast(`Learn ${found.missing_prerequisites.map((m) => m.name).join(', ')} before ${found.name}`)
                    } else if (found.status === 'known') {
                      toast(`${found.name}: Known (${found.tier})`)
                    } else {
                      toast(`${found.name}: Prerequisites met — ready to study next!`)
                    }
                  }
                }}
              >
                <Background />
                <Controls showInteractive={false} />
              </ReactFlow>
            </div>

            {selectedNode && (
              <div className="ai mt-3 text-sm grid gap-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <b>
                    {selectedNode.name} ·{' '}
                    {selectedNode.status === 'known'
                      ? `Known (${selectedNode.tier})`
                      : selectedNode.status === 'ready'
                        ? 'Ready to learn next'
                        : `Locked (learn ${selectedNode.missing_prerequisites.map((m) => m.name).join(', ')} first)`}
                  </b>
                  <button type="button" className="btn s g" onClick={() => setSelectedNode(null)}>
                    Close
                  </button>
                </div>
                <div className="text-xs">
                  <b>Topics to study:</b> {(selectedNode.topics || []).join(' · ')}
                </div>
                {(selectedNode.unlocks || []).length > 0 && (
                  <div className="text-xs mut">
                    <b>Unlocks next:</b> {selectedNode.unlocks.join(', ')}
                  </div>
                )}
              </div>
            )}
          </div>

          {(data.learning_roadmap?.stages || []).length > 0 && (
            <div className="card">
              <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
                <div>
                  <h3 className="mb-0">Learning roadmap &amp; topics to study</h3>
                  <small className="mut">Follow the stages in order from your current skills to your target career goals.</small>
                </div>
                <span className="clean-chip">
                  {data.learning_roadmap.stages.length} stage(s) · {data.learning_roadmap.summary?.total_in_path || 0} skills
                </span>
              </div>

              <div className="grid gap-4">
                {data.learning_roadmap.stages.map((st, idx) => (
                  <div key={st.stage_number} className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)] grid gap-3">
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <b className="text-base">{st.title}</b>
                      <span className="clean-chip">{st.items.length} skill(s)</span>
                    </div>

                    <div className="grid md:grid-cols-2 gap-3 items-start">
                      {st.items.map((it) => {
                        const chipTone = it.status === 'known' ? 'ok' : it.status === 'ready' ? 'warn' : 'bad'
                        const statusText =
                          it.status === 'known'
                            ? `Known · ${it.tier}`
                            : it.status === 'ready'
                              ? 'Ready Next'
                              : `After: ${it.missing_prerequisites.join(', ')}`
                        return (
                          <div key={it.skill_id} className={`clean-row ${it.status === 'ready' ? 'car' : ''}`}>
                            <div className="w-full grid gap-2">
                              <div className="flex items-center justify-between gap-2 flex-wrap">
                                <div className="flex items-center gap-2 flex-wrap">
                                  <b>{it.skill_name}</b>
                                  {it.in_goal && <span className="clean-chip">Goal skill</span>}
                                </div>
                                <span className={`clean-chip ${chipTone}`}>{statusText}</span>
                              </div>

                              {it.prerequisites.length > 0 && (
                                <div className="text-xs mut">
                                  <b>From:</b> {it.prerequisites.join(', ')}
                                </div>
                              )}

                              <div className="text-xs">
                                <b>Topics to study:</b>
                                <ul className="list-disc pl-5 mt-1 grid gap-0.5 mut">
                                  {(it.topics_to_study || []).map((tp) => (
                                    <li key={tp}>{tp}</li>
                                  ))}
                                </ul>
                              </div>

                              <div className="flex items-center justify-between gap-2 flex-wrap pt-1 border-t border-dashed border-[var(--ln)] text-xs">
                                <span className="mut">
                                  {it.unlocks.length > 0 ? `→ Unlocks: ${it.unlocks.join(', ')}` : 'Goal milestone skill'}
                                </span>
                                {it.status === 'known' && (
                                  <button type="button" className="btn s g" onClick={() => startDiagnostic(it.skill_id, true, quizCount)}>
                                    Quiz
                                  </button>
                                )}
                              </div>
                            </div>
                          </div>
                        )
                      })}
                    </div>

                    {idx < data.learning_roadmap.stages.length - 1 && (
                      <div className="text-center text-xs font-bold mut">↓ Next Stage in Flow ↓</div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: Skill Quiz History */}
      {tab === 3 && (
        <div className="card grid gap-3">
          <h3 className="mb-0">Skill Quiz & Rank History</h3>
          {!skillHistory.length ? (
            <p className="text-sm mut mb-0">No completed skill diagnostic quizzes yet. Take a quiz on any skill to get your rank!</p>
          ) : (
            <div className="grid gap-2">
              {skillHistory.map((h) => (
                <div key={h.id} className="clean-row">
                  <div>
                    <b>{h.title}</b>
                    <small className="mut block">
                      {new Date(h.completed_at).toLocaleString()} · {h.source}
                    </small>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className="clean-chip">
                      {h.score}/{h.total} ({h.accuracy_pct}%)
                    </span>
                    {h.assigned_tier && (
                      <span
                        className={`chip ${
                          h.assigned_tier === 'Advanced' ? 'ok' : h.assigned_tier === 'Intermediate' ? 'warn' : ''
                        }`}
                      >
                        {h.assigned_tier}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Add Skill Modal (Admin approval) */}
      <Modal open={addSkillOpen} onClose={() => setAddSkillOpen(false)} title="Propose a New Skill">
        <form className="grid gap-3" onSubmit={submitSuggestSkill}>
          <p className="text-xs mut">
            Submit a new skill if it is missing from the list. If valid, Admin will accept it and all students will see it.
          </p>
          <label className="grid gap-1 text-sm font-semibold">
            Skill name
            <input
              type="text"
              required
              placeholder="e.g. FastAPI, Rust, LangChain"
              value={newSkill.name}
              onChange={(e) => setNewSkill({ ...newSkill, name: e.target.value })}
            />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Category
            <input
              type="text"
              placeholder="e.g. Backend, AI/ML, Cloud"
              value={newSkill.category}
              onChange={(e) => setNewSkill({ ...newSkill, category: e.target.value })}
            />
          </label>
          <button className="btn">Submit for Admin Approval</button>
        </form>
      </Modal>

      {/* Add Career Goal Modal (Admin approval) */}
      <Modal open={addGoalOpen} onClose={() => setAddGoalOpen(false)} title="Propose a New Career Goal">
        <form className="grid gap-3" onSubmit={submitSuggestGoal}>
          <p className="text-xs mut">
            Submit a new career goal and pick skills for it. If valid, Admin will accept it and all students will see it.
          </p>
          <label className="grid gap-1 text-sm font-semibold">
            Career goal title
            <input
              type="text"
              required
              placeholder="e.g. Robotics Engineer"
              value={newGoal.name}
              onChange={(e) => setNewGoal({ ...newGoal, name: e.target.value })}
            />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Description (optional)
            <textarea
              rows={2}
              placeholder="Short description of this career path"
              value={newGoal.description}
              onChange={(e) => setNewGoal({ ...newGoal, description: e.target.value })}
            />
          </label>
          <div className="grid gap-1 text-sm font-semibold">
            <span>Skills for this career goal ({newGoal.skill_ids.length} selected)</span>
            <div className="pill-box">
              {(data.skills || []).slice(0, 60).map((s) => {
                const picked = newGoal.skill_ids.includes(s.id)
                return (
                  <button
                    key={s.id}
                    type="button"
                    className={`branch-pill ${picked ? 'on' : ''}`}
                    onClick={() =>
                      setNewGoal((g) => ({
                        ...g,
                        skill_ids: picked ? g.skill_ids.filter((id) => id !== s.id) : [...g.skill_ids, s.id],
                      }))
                    }
                  >
                    {picked ? '✓ ' : '+ '}
                    {s.name}
                  </button>
                )
              })}
            </div>
          </div>
          <button className="btn">Submit for Admin Approval</button>
        </form>
      </Modal>
    </div>
  )
}
