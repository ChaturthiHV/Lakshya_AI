import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import ReactFlow, { Background, Controls, MarkerType } from 'reactflow'
import 'reactflow/dist/style.css'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { QuizRunner } from '../components/QuizRunner'
import { StarButton } from '../components/StarButton'
import { StarredPanel } from '../components/StarredPanel'
import { Bar, Empty, GapSkills, Icon, Modal } from '../ui'

/**
 * Skills & gap.
 * Skills and career goals are chosen once (sign-up / Profile), so nothing is picked again here.
 * This page is for: quizzes on your skills, where you went wrong, the gap to your career goals,
 * the roadmap to close it, your quiz history and your starred questions.
 */
const TABS = ['My skills & quizzes', 'Subjects → skills', 'Skill gap', 'Roadmap', 'Quiz history', 'Starred questions']

const STATUS = {
  verified: { label: 'Passed · counts as known', tone: 'ok' },
  needs_practice: { label: 'Needs practice', tone: 'warn' },
  pending_quiz: { label: 'Quiz pending', tone: '' },
  new: { label: 'Not tested yet', tone: '' },
}

export function SkillsPage() {
  const { user, toast, quizRequest, setQuizRequest } = useApp()
  const navigate = useNavigate()
  const [data, setData] = useState(null)
  const [tab, setTab] = useState(0)
  const [history, setHistory] = useState([])
  const [historySkill, setHistorySkill] = useState('ALL')

  // quiz state
  const [quizCount, setQuizCount] = useState(30)
  const [quiz, setQuiz] = useState(null)
  const [quizAns, setQuizAns] = useState({})
  const [quizResult, setQuizResult] = useState(null)
  const [quizBusy, setQuizBusy] = useState(false)
  const [quizFocus, setQuizFocus] = useState([])

  // roadmap graph + history review
  const [showGraph, setShowGraph] = useState(false)
  const [selectedNode, setSelectedNode] = useState(null)
  const [review, setReview] = useState(null)
  const [mistakesOnly, setMistakesOnly] = useState(false)

  const load = async () => {
    if (!user) return
    const [res, hist] = await Promise.all([
      api('/api/student/career/skills'),
      api('/api/student/history?quiz_type=skill_diagnostic&limit=100').catch(() => ({ quiz_history: [] })),
    ])
    setData(res)
    setHistory(hist.quiz_history || [])
  }

  useEffect(() => {
    load()
  }, [user])

  const skillById = useMemo(() => Object.fromEntries((data?.skills || []).map((s) => [s.id, s])), [data])

  // Only the student's own skills (chosen at sign-up / in Profile). Needs-practice first, then untested, then passed.
  const mySkills = useMemo(() => {
    const order = { needs_practice: 0, pending_quiz: 1, new: 2, verified: 3 }
    return (data?.skills || [])
      .filter((s) => s.is_known)
      .sort((a, b) => (order[a.status] ?? 2) - (order[b.status] ?? 2) || a.name.localeCompare(b.name))
  }, [data])

  const knownNames = useMemo(
    () => new Set((data?.skills || []).filter((s) => s.is_verified).map((s) => s.name)),
    [data]
  )

  const stats = useMemo(
    () => ({
      passed: mySkills.filter((s) => s.is_verified).length,
      practice: mySkills.filter((s) => s.status === 'needs_practice').length,
      quizzes: history.length,
    }),
    [mySkills, history]
  )

  const historySkills = useMemo(() => {
    const m = new Map()
    history.forEach((h) => h.skill_id && m.set(h.skill_id, h.skill_name || h.title))
    return Array.from(m.entries())
  }, [history])

  const shownHistory = history.filter((h) => historySkill === 'ALL' || String(h.skill_id) === historySkill)

  // ---------- quiz ----------
  // Every quiz is a pass/fail check with fresh AI questions; passing moves the skill to "known".
  const startQuiz = async (skillId, { refresh = false, count = quizCount, focus = [], mode = 'verify' } = {}) => {
    setQuizBusy(true)
    setQuizResult(null)
    setQuizAns({})
    setQuizFocus(focus)
    try {
      const qs = new URLSearchParams({ count: String(count), refresh: String(refresh), mode })
      if (focus.length) qs.set('focus', focus.join(','))
      const q = await api(`/api/student/career/diagnostic/${skillId}?${qs.toString()}`)
      setQuiz(q)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  // "I know this" on a gap skill: recorded, becomes known only after the quiz is passed.
  const verifyGapSkill = async (skillId) => {
    try {
      await api(`/api/student/career/skills/${skillId}/claim`, { method: 'POST' })
      await startQuiz(skillId)
    } catch (ex) {
      toast(ex.message)
    }
  }

  // Another page (Opportunities) asked for a quiz
  useEffect(() => {
    if (quizRequest && user) {
      startQuiz(quizRequest.skillId, { count: 30, mode: quizRequest.mode || 'verify' })
      setQuizRequest(null)
    }
  }, [quizRequest, user])

  const submitQuiz = async () => {
    if (!quiz) return
    setQuizBusy(true)
    try {
      const res = await api('/api/student/career/diagnostic/submit', {
        method: 'POST',
        body: { skill_id: quiz.skill_id, attempt_id: quiz.attempt_id, answers: quizAns },
      })
      setQuizResult(res)
      toast(res.passed ? `${quiz.skill_name}: passed` : `${quiz.skill_name}: ${res.correct}/${res.total} — check the topics to focus on`)
      await load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const closeQuiz = () => {
    setQuiz(null)
    setQuizResult(null)
    setQuizFocus([])
  }

  const openReview = async (attemptId, skillName) => {
    try {
      const d = await api(`/api/student/history/quiz/${attemptId}`)
      setMistakesOnly(false)
      setReview({ ...d, skill_name: skillName })
    } catch (ex) {
      toast(ex.message)
    }
  }

  const openCareerTools = (names, goalId) => {
    const p = new URLSearchParams()
    if (names.length) p.set('focus', names.join(','))
    if (goalId) p.set('goal', String(goalId))
    navigate(`/courses?${p.toString()}`)
  }

  // One star button for a reviewed question (used after a quiz and in history review)
  const starFor = (d, skillName) => (
    <StarButton
      type="quiz_question"
      text={d.prompt}
      title={d.prompt}
      payload={{
        prompt: d.prompt,
        options: d.options || [],
        topic: d.topic,
        correct_answer: d.correct_answer,
        your_answer: d.your_answer,
        correct: d.correct,
        feedback: d.feedback,
        skill_name: skillName,
      }}
    />
  )

  // ---------- roadmap graph ----------
  const { nodes, edges } = useMemo(() => {
    if (!data?.prerequisite_graph) return { nodes: [], edges: [] }
    const g = data.prerequisite_graph
    return {
      nodes: g.nodes.map((n) => {
        const isKnown = n.status === 'known'
        const isReady = n.status === 'ready'
        return {
          id: String(n.id),
          position: { x: n.x, y: n.y },
          data: { label: `${isKnown ? '✓ ' : isReady ? '→ ' : 'Locked: '}${n.name}${isReady ? ' (next)' : ''}` },
          style: {
            border: `2px ${n.locked ? 'dashed' : 'solid'} ${isKnown ? '#00a86b' : isReady ? '#0e1a4f' : '#f0436a'}`,
            borderRadius: 8,
            fontWeight: 700,
            fontSize: 12,
            background: isKnown ? '#d9f7ea' : isReady ? '#fff4cc' : '#fde8ee',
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

  if (!user) return <Empty t="Skills & gap" d="Sign in to take skill quizzes, see your career-goal gaps and your roadmap." />
  if (!data) return <div className="card">Loading your skills...</div>

  // ---------- focused quiz screen ----------
  if (quiz) {
    return (
      <div className="card grid gap-4">
        <div className="flex items-center gap-3 flex-wrap">
          <button type="button" className="btn s g" onClick={closeQuiz}>
            ← Back to Skills
          </button>
          <div>
            <h2 className="mb-0 text-2xl">{quiz.skill_name} quiz</h2>
            <small className="mut">
              {quizFocus.length
                ? `Fresh questions that lean on your weak topics: ${quizFocus.join(', ')}.`
                : 'Fresh AI questions every time. Pass it and this skill counts as known; after you submit you will see which topics to focus on.'}
            </small>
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
            startQuiz(quiz.skill_id, { refresh: true, count: n })
          }}
          onRefresh={() => startQuiz(quiz.skill_id, { refresh: true, count: quizCount })}
          onPracticeWeak={(topics) => startQuiz(quiz.skill_id, { refresh: true, count: quizCount, focus: topics })}
          onSubmit={submitQuiz}
          onClose={closeQuiz}
          submitLabel="Submit quiz"
          renderStar={(d) => starFor(d, quiz.skill_name)}
        />
      </div>
    )
  }

  const goalGaps = data.goal_gaps || []
  const roadmap = data.learning_roadmap

  return (
    <div className="grid gap-6">
      <div className="tabs mb-0">
        {TABS.map((lbl, idx) => (
          <button key={lbl} type="button" className={tab === idx ? 'on' : ''} onClick={() => setTab(idx)}>
            {lbl}
            {idx === 3 && history.length ? ` (${history.length})` : ''}
          </button>
        ))}
      </div>

      {/* ---------- 1. My skills & quizzes ---------- */}
      {tab === 0 && (
        <div className="card grid gap-4">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h3 className="mb-0">Your skills ({mySkills.length})</h3>
              <small className="mut">
                These come from your profile. Take a quiz on any of them to check it and see exactly which topics to work on.
              </small>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              <select className="w-auto text-xs" value={quizCount} onChange={(e) => setQuizCount(Number(e.target.value))}>
                <option value={10}>10 questions</option>
                <option value={20}>20 questions</option>
                <option value={30}>30 questions</option>
              </select>
              <button type="button" className="btn s g" onClick={() => navigate('/onboarding')}>
                Edit skills in profile
              </button>
            </div>
          </div>

          {mySkills.length > 0 && (
            <div className="flex flex-wrap gap-2">
              <span className="clean-chip ok">{stats.passed} passed</span>
              <span className="clean-chip warn">{stats.practice} need practice</span>
              <span className="clean-chip">{stats.quizzes} quizzes taken</span>
            </div>
          )}

          {!mySkills.length ? (
            <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
              You have not added any skills yet. Add the skills you know in your profile and they will show up here with a quiz for each.
            </div>
          ) : (
            <div className="grid md:grid-cols-2 gap-3 items-start">
              {mySkills.map((s) => {
                const st = STATUS[s.status] || STATUS.new
                return (
                  <div key={s.id} className="clean-row" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 10 }}>
                    <div className="flex items-center justify-between gap-2 flex-wrap">
                      <div className="grid">
                        <b>{s.name}</b>
                        <small className="mut">{s.category}</small>
                        {s.subjects?.length > 0 && <small className="mut">Builds on: {s.subjects.join(' · ')}</small>}
                      </div>
                      <span className={`clean-chip ${st.tone}`}>{st.label}</span>
                    </div>

                    {s.last_score_pct !== null && s.last_score_pct !== undefined && (
                      <div className="grid gap-1">
                        <div className="flex justify-between text-xs mut">
                          <span>
                            Last quiz: {s.last_score}/{s.last_total}
                          </span>
                          <span>
                            {s.last_score_pct}% · {s.attempts} attempt{s.attempts === 1 ? '' : 's'}
                          </span>
                        </div>
                        <Bar pct={s.last_score_pct} color={s.last_score_pct >= 60 ? 'var(--ok)' : 'var(--ac2)'} />
                      </div>
                    )}

                    {s.weak_topics?.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        <b>Focus on:</b>
                        {s.weak_topics.map((tp) => (
                          <span key={tp} className="clean-chip bad">
                            {tp}
                          </span>
                        ))}
                      </div>
                    )}

                    <div className="flex gap-2 flex-wrap">
                      <button type="button" className="btn s" disabled={quizBusy} onClick={() => startQuiz(s.id, { refresh: s.attempts > 0 })}>
                        {s.attempts > 0 ? 'Retake with new questions' : 'Take quiz'}
                      </button>
                      {s.weak_topics?.length > 0 && (
                        <button
                          type="button"
                          className="btn s g"
                          disabled={quizBusy}
                          onClick={() => startQuiz(s.id, { refresh: true, focus: s.weak_topics })}
                        >
                          Practice weak topics
                        </button>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* ---------- 2. Subject -> skill mapping ---------- */}
      {tab === 1 && (
        <div className="card grid gap-4">
          <div>
            <h3 className="mb-0">Subjects → skills</h3>
            <small className="mut">Which of your subjects build which skill, and where you stand on each skill.</small>
          </div>
          {!(data?.subject_skill_map || []).length ? (
            <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
              No subjects found for your scheme, branch and semester yet.
            </div>
          ) : (
            <div className="grid md:grid-cols-2 gap-3 items-start">
              {data.subject_skill_map.map((sub) => (
                <div key={sub.subject_id} className="clean-row" style={{ flexDirection: 'column', alignItems: 'stretch', gap: 8 }}>
                  <div className="grid">
                    <b>{sub.name}</b>
                    <small className="mut">{sub.code} · Semester {sub.semester}</small>
                  </div>
                  {sub.skills.length === 0 ? (
                    <small className="mut">No skill is linked to this subject yet. Your admin can map one.</small>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {sub.skills.map((k) => {
                        const st = STATUS[k.status] || STATUS.new
                        return (
                          <span key={k.skill_id} className={`clean-chip ${st.tone}`} title={st.label}>
                            {k.skill_name} · {st.label}
                          </span>
                        )
                      })}
                    </div>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ---------- 2. Skill gap ---------- */}
      {tab === 2 && (
        <div className="card grid gap-4">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h3 className="mb-0">Gap to your career goals ({goalGaps.length})</h3>
              <small className="mut">
                A skill counts as known only after you pass its quiz. Everything else for the goal is your gap.
              </small>
            </div>
            <button type="button" className="btn s g" onClick={() => navigate('/profile')}>
              Change career goals in profile
            </button>
          </div>

          {!goalGaps.length ? (
            <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
              No career goal selected yet. Pick one or more in your profile to see what you already know and what is left to learn.
            </div>
          ) : (
            <div className="grid lg:grid-cols-2 gap-4 items-start">
              {goalGaps.map((gg) => {
                const knowList = gg.skills_i_know || []
                const learnList = gg.skills_to_learn || []
                return (
                  <div key={gg.goal_id} className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)] grid gap-3">
                    <div className="flex items-start justify-between gap-2 flex-wrap">
                      <div>
                        <b className="text-base">{gg.goal_name}</b>
                        <div className="mut text-xs">
                          {knowList.length} known · {learnList.length} to learn
                        </div>
                      </div>
                      <span className={`clean-chip ${learnList.length === 0 ? 'ok' : 'warn'}`}>{gg.readiness_pct}% ready</span>
                    </div>
                    <Bar pct={gg.readiness_pct} color="var(--ok)" />

                    <div className="grid gap-2">
                      <div className="text-xs font-bold uppercase tracking-wide mut">You know ({knowList.length})</div>
                      {!knowList.length ? (
                        <div className="text-xs mut">None of this goal's skills are passed yet.</div>
                      ) : (
                        <div className="grid gap-1.5">
                          {knowList.map((sk) => (
                            <div
                              key={sk.skill_id}
                              className="flex items-center justify-between gap-2 flex-wrap text-xs p-2.5 rounded-lg border border-[var(--ln)] bg-[var(--pa)]"
                            >
                              <div className="flex items-center gap-2 flex-wrap">
                                <b className="text-sm">{sk.skill_name}</b>
                                <span className="clean-chip ok">Passed</span>
                              </div>
                              <button type="button" className="btn s g" onClick={() => startQuiz(sk.skill_id, { refresh: true })}>
                                Retake
                              </button>
                            </div>
                          ))}
                        </div>
                      )}
                    </div>

                    <div className="grid gap-2 pt-2 border-t border-dashed border-[var(--ln)]">
                      {!learnList.length ? (
                        <div className="text-xs font-semibold" style={{ color: 'var(--ok)' }}>
                          You have passed every skill listed for {gg.goal_name}.
                        </div>
                      ) : (
                        <GapSkills
                          missing={learnList.map((sk) => ({ id: sk.skill_id, name: sk.skill_name, status: sk.status }))}
                          onVerify={verifyGapSkill}
                          onCourses={() => openCareerTools(learnList.map((sk) => sk.skill_name), gg.goal_id)}
                        />
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {/* ---------- 3. Roadmap ---------- */}
      {tab === 3 && (
        <div className="grid gap-6">
          <div className="card grid gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h3 className="mb-0">Your roadmap</h3>
                <small className="mut">
                  {goalGaps.length
                    ? 'Follow the stages in order. Each one builds on skills you have already passed.'
                    : 'Pick a career goal in your profile to get a roadmap built from the skills you already know.'}
                </small>
              </div>
              <div className="flex flex-wrap gap-2">
                <span className="clean-chip ok">✓ Known ({roadmap?.summary?.known_count ?? 0})</span>
                <span className="clean-chip warn">→ Ready next ({roadmap?.summary?.ready_next_count ?? 0})</span>
                <span className="clean-chip bad"><Icon name="lock" size={13} /> Needs a prerequisite ({roadmap?.summary?.locked_count ?? 0})</span>
              </div>
            </div>
          </div>

          {(roadmap?.stages || []).map((st, idx) => (
            <div key={st.stage_number} className="card grid gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <b className="text-base">{st.title}</b>
                <span className="clean-chip">{st.items.length} skill(s)</span>
              </div>

              <div className="grid md:grid-cols-2 gap-3 items-start">
                {st.items.map((it) => {
                  const row = skillById[it.skill_id]
                  const builtOn = (it.prerequisites || []).filter((n) => knownNames.has(n))
                  const weak = row?.weak_topics || []
                  const chip = it.status === 'known' ? 'ok' : it.status === 'ready' ? 'warn' : 'bad'
                  const text =
                    it.status === 'known'
                      ? 'Known'
                      : it.status === 'ready'
                        ? 'Ready to learn'
                        : `Learn first: ${(it.missing_prerequisites || []).join(', ')}`
                  return (
                    <div key={it.skill_id} className={`clean-row ${it.status === 'ready' ? 'car' : ''}`}>
                      <div className="w-full grid gap-2">
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <div className="flex items-center gap-2 flex-wrap">
                            <b>{it.skill_name}</b>
                            {it.in_goal && <span className="clean-chip">Goal skill</span>}
                          </div>
                          <span className={`clean-chip ${chip}`}>{text}</span>
                        </div>

                        {builtOn.length > 0 && (
                          <div className="text-xs">
                            <b>Builds on what you know:</b> {builtOn.join(', ')}
                          </div>
                        )}

                        {weak.length > 0 && (
                          <div className="flex flex-wrap items-center gap-1.5 text-xs">
                            <b>Revise first:</b>
                            {weak.map((tp) => (
                              <span key={tp} className="clean-chip bad">
                                {tp}
                              </span>
                            ))}
                          </div>
                        )}

                        {it.status !== 'known' && (it.topics_to_study || []).length > 0 && (
                          <div className="text-xs">
                            <b>Topics to study:</b>
                            <ul className="list-disc pl-5 mt-1 grid gap-0.5 mut">
                              {it.topics_to_study.map((tp) => (
                                <li key={tp}>{tp}</li>
                              ))}
                            </ul>
                          </div>
                        )}

                        <div className="flex items-center justify-between gap-2 flex-wrap pt-1 border-t border-dashed border-[var(--ln)] text-xs">
                          <span className="mut">
                            {(it.unlocks || []).length > 0 ? `Unlocks: ${it.unlocks.join(', ')}` : 'Goal milestone'}
                          </span>
                          {it.status === 'known' ? (
                            <button type="button" className="btn s g" onClick={() => startQuiz(it.skill_id, { refresh: true })}>
                              Retake quiz
                            </button>
                          ) : (
                            <button type="button" className="btn s g" onClick={() => verifyGapSkill(it.skill_id)}>
                              I know this — quiz me
                            </button>
                          )}
                        </div>
                      </div>
                    </div>
                  )
                })}
              </div>

              {idx < roadmap.stages.length - 1 && <div className="text-center text-xs font-bold mut">↓ Next stage ↓</div>}
            </div>
          ))}

          {!(roadmap?.stages || []).length && goalGaps.length > 0 && (
            <div className="card text-sm mut">Nothing left to learn for your goals right now. Nice work.</div>
          )}

          {nodes.length > 0 && (
            <div className="card grid gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div>
                  <h3 className="mb-0">Prerequisite graph</h3>
                  <small className="mut">How the skills connect. Tap a skill to see its topics.</small>
                </div>
                <button type="button" className="btn s g" onClick={() => setShowGraph((v) => !v)}>
                  {showGraph ? 'Hide graph' : 'Show graph'}
                </button>
              </div>
              {showGraph && (
                <>
                  <div className="h-[420px] border-2 border-[var(--bd)] rounded-lg bg-[var(--bg)]">
                    <ReactFlow
                      nodes={nodes}
                      edges={edges}
                      fitView
                      nodesDraggable={false}
                      onNodeClick={(_, node) => {
                        const found = data.prerequisite_graph.nodes.find((x) => String(x.id) === node.id)
                        if (found) setSelectedNode(found)
                      }}
                    >
                      <Background />
                      <Controls showInteractive={false} />
                    </ReactFlow>
                  </div>
                  {selectedNode && (
                    <div className="ai text-sm grid gap-2">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <b>
                          {selectedNode.name} ·{' '}
                          {selectedNode.status === 'known'
                            ? 'Known'
                            : selectedNode.status === 'ready'
                              ? 'Ready to learn next'
                              : `Learn ${selectedNode.missing_prerequisites.map((m) => m.name).join(', ')} first`}
                        </b>
                        <button type="button" className="btn s g" onClick={() => setSelectedNode(null)}>
                          Close
                        </button>
                      </div>
                      <div className="text-xs">
                        <b>Topics:</b> {(selectedNode.topics || []).join(' · ')}
                      </div>
                    </div>
                  )}
                </>
              )}
            </div>
          )}
        </div>
      )}

      {/* ---------- 4. Quiz history ---------- */}
      {tab === 4 && (
        <div className="card grid gap-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h3 className="mb-0">Quiz history</h3>
              <small className="mut">Every skill quiz you finished. Open one to review each question and star the ones to revise.</small>
            </div>
            {historySkills.length > 1 && (
              <select className="w-auto text-xs" value={historySkill} onChange={(e) => setHistorySkill(e.target.value)}>
                <option value="ALL">All skills</option>
                {historySkills.map(([id, name]) => (
                  <option key={id} value={String(id)}>
                    {name}
                  </option>
                ))}
              </select>
            )}
          </div>

          {!shownHistory.length ? (
            <p className="text-sm mut mb-0">No skill quizzes yet. Take one from My skills &amp; quizzes.</p>
          ) : (
            <div className="grid gap-2">
              {shownHistory.map((h) => (
                <div key={h.id} className="clean-row" style={{ flexWrap: 'wrap' }}>
                  <div className="flex-1 min-w-[200px] grid gap-1">
                    <b>{h.skill_name || h.title}</b>
                    <small className="mut">{new Date(h.completed_at).toLocaleString()}</small>
                    {h.weak_topics?.length > 0 && (
                      <div className="flex flex-wrap items-center gap-1.5 text-xs">
                        <b>Focus on:</b>
                        {h.weak_topics.map((tp) => (
                          <span key={tp} className="clean-chip bad">
                            {tp}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`clean-chip ${h.accuracy_pct >= 60 ? 'ok' : 'warn'}`}>
                      {h.score}/{h.total} ({Math.round(h.accuracy_pct)}%)
                    </span>
                    <button type="button" className="btn s g" onClick={() => openReview(h.id, h.skill_name || h.title)}>
                      Review
                    </button>
                    {h.skill_id && (
                      <button
                        type="button"
                        className="btn s"
                        disabled={quizBusy}
                        onClick={() => startQuiz(h.skill_id, { refresh: true, focus: h.weak_topics || [] })}
                      >
                        Retake with new questions
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* ---------- 5. Starred questions ---------- */}
      {tab === 5 && <StarredPanel only="quiz_question" heading="quiz questions" />}

      {/* Review of one finished quiz */}
      <Modal open={!!review} onClose={() => setReview(null)} title={review ? `${review.skill_name || review.title} · review` : ''}>
        {review && (
          <div className="grid gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <b>
                Score: {review.score}/{review.total} ({Math.round(review.accuracy_pct)}%)
              </b>
              <label className="flex items-center gap-1.5 text-xs font-semibold cursor-pointer">
                <input type="checkbox" className="w-4 h-4" checked={mistakesOnly} onChange={(e) => setMistakesOnly(e.target.checked)} />
                Mistakes only
              </label>
            </div>
            {review.weak_topics?.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-xs">
                <b>Focus on:</b>
                {review.weak_topics.map((tp) => (
                  <span key={tp} className="clean-chip bad">
                    {tp}
                  </span>
                ))}
              </div>
            )}
            {(review.details || [])
              .filter((d) => !mistakesOnly || !d.correct)
              .map((d, i) => (
                <div key={d.question_id || i} className="p-3 rounded-lg border-2 border-[var(--bd)] bg-[var(--pa)] text-xs grid gap-1">
                  <b>
                    {d.correct ? '✓ Correct' : '✗ Incorrect'}
                    {d.topic ? ` · ${d.topic}` : ''}
                  </b>
                  <div className="font-semibold text-sm">{d.prompt}</div>
                  <div className="mut">
                    <b>Your answer:</b> {d.your_answer || 'Skipped'}
                  </div>
                  {!d.correct && (
                    <div>
                      <b>Correct answer:</b> {d.correct_answer}
                    </div>
                  )}
                  {d.feedback && <div className="mut">{d.feedback}</div>}
                  <div>{starFor(d, review.skill_name)}</div>
                </div>
              ))}
          </div>
        )}
      </Modal>
    </div>
  )
}
