import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { CleanText, Empty, Modal, Stat } from '../ui'

const AI_FEATURES = [
  ['ALL', 'All'],
  ['explain', 'Explanations'],
  ['doubt_chat', 'Subject Doubts'],
  ['flashcards', 'Flashcards'],
  ['translate', 'Translations'],
  ['copilot', 'Copilot'],
  ['courses', 'Course Advice'],
  ['projects', 'Project Ideas'],
]

export function HistoryPage() {
  const { user, toast } = useApp()
  const [data, setData] = useState(null)
  const [tab, setTab] = useState(0) // 0: AI History, 1: Quiz History
  const [featureFilter, setFeatureFilter] = useState('ALL')
  const [quizFilter, setQuizFilter] = useState('ALL')
  const [expandedAiId, setExpandedAiId] = useState(null)
  const [reviewAttempt, setReviewAttempt] = useState(null)

  const load = async () => {
    if (!user) return
    const params = new URLSearchParams({ limit: '100' })
    if (featureFilter !== 'ALL') params.set('feature', featureFilter)
    if (quizFilter !== 'ALL') params.set('quiz_type', quizFilter)
    const res = await api(`/api/student/history?${params.toString()}`)
    setData(res)
  }

  useEffect(() => {
    load()
  }, [user, featureFilter, quizFilter])

  const openQuizReview = async (attemptId) => {
    const detail = await api(`/api/student/history/quiz/${attemptId}`)
    setReviewAttempt(detail)
  }

  const deleteAi = async (id) => {
    await api(`/api/student/history/ai/${id}`, { method: 'DELETE' })
    toast('History entry deleted')
    load()
  }

  const deleteQuiz = async (id) => {
    await api(`/api/student/history/quiz/${id}`, { method: 'DELETE' })
    toast('Quiz attempt deleted')
    load()
  }

  if (!user) return <Empty t="AI & Quiz History" d="Sign in to review everything AI explained, flashcards generated, and all your quiz scores." />
  if (!data) return <div className="card">Loading your AI &amp; Quiz history...</div>

  const { stats, ai_history, quiz_history } = data

  return (
    <div className="grid gap-6">
      <div className="grid g3">
        <Stat t="AI Responses Saved" v={stats.total_ai_interactions} d="Explanations, flashcards, chats & picks" />
        <Stat
          t="Quizzes Completed"
          v={stats.total_quizzes}
          d={`${stats.chapter_quizzes_count} chapter · ${stats.skill_quizzes_count} skill`}
        />
        <Stat
          t="Avg Chapter Score"
          v={stats.avg_chapter_accuracy != null ? `${stats.avg_chapter_accuracy}%` : '—'}
          d={`${stats.verified_skills_count} skill(s) verified`}
        />
      </div>

      <div className="tabs mb-0">
        <button type="button" className={tab === 0 ? 'on' : ''} onClick={() => setTab(0)}>
          AI Conversations &amp; Flashcards ({ai_history.length})
        </button>
        <button type="button" className={tab === 1 ? 'on' : ''} onClick={() => setTab(1)}>
          Quiz Scores &amp; Reviews ({quiz_history.length})
        </button>
      </div>

      {tab === 0 && (
        <div className="card grid gap-4">
          <div className="flex flex-wrap gap-2">
            {AI_FEATURES.map(([key, lbl]) => (
              <button
                key={key}
                type="button"
                className={`branch-pill ${featureFilter === key ? 'on' : ''}`}
                onClick={() => setFeatureFilter(key)}
              >
                {lbl}
              </button>
            ))}
          </div>

          {!ai_history.length ? (
            <p className="text-sm mut mb-0">No saved AI history for this filter yet.</p>
          ) : (
            <div className="grid gap-3">
              {ai_history.map((item) => {
                const isOpen = expandedAiId === item.id
                const cards = item.feature === 'flashcards' && Array.isArray(item.response_json) ? item.response_json : null
                return (
                  <div key={item.id} className="p-3.5 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2">
                    <div className="flex items-start justify-between gap-2 flex-wrap">
                      <div>
                        <b className="text-sm">{item.title}</b>
                        <div className="text-xs mut">
                          {new Date(item.created_at).toLocaleString()}
                          {item.subject_label ? ` · ${item.subject_label}` : ''}
                          {item.skill_name ? ` · ${item.skill_name}` : ''}
                          {item.source ? ` · ${item.source}` : ''}
                        </div>
                      </div>
                      <div className="flex items-center gap-2 flex-wrap">
                        <span className="clean-chip">{item.feature}</span>
                        <button
                          type="button"
                          className="btn s g"
                          onClick={() => setExpandedAiId(isOpen ? null : item.id)}
                        >
                          {isOpen ? 'Collapse' : 'View Full'}
                        </button>
                        <button type="button" className="btn s g" onClick={() => deleteAi(item.id)}>
                          Delete
                        </button>
                      </div>
                    </div>

                    {item.prompt_text && (
                      <div className="text-xs mut">
                        <b>Asked:</b> {item.prompt_text}
                      </div>
                    )}

                    <CleanText
                      text={isOpen ? item.response_text : `${item.response_text.slice(0, 260)}${item.response_text.length > 260 ? '...' : ''}`}
                      className="text-sm leading-relaxed"
                    />

                    {isOpen && cards && (
                      <div className="grid sm:grid-cols-2 gap-2 pt-2 border-t border-dashed border-[var(--ln)]">
                        {cards.map((c, idx) => (
                          <div key={idx} className="p-2.5 rounded-lg border border-[var(--bd)] bg-[var(--pa)] text-xs">
                            <b>{c.front}</b>
                            <p className="mut mt-1 mb-0">{c.back}</p>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                )
              })}
            </div>
          )}
        </div>
      )}

      {tab === 1 && (
        <div className="card grid gap-4">
          <div className="flex flex-wrap gap-2">
            {[
              ['ALL', 'All Quizzes'],
              ['chapter_quiz', 'Chapter Quizzes'],
              ['skill_diagnostic', 'Skill Rank Assessments'],
            ].map(([k, lbl]) => (
              <button
                key={k}
                type="button"
                className={`branch-pill ${quizFilter === k ? 'on' : ''}`}
                onClick={() => setQuizFilter(k)}
              >
                {lbl}
              </button>
            ))}
          </div>

          {!quiz_history.length ? (
            <p className="text-sm mut mb-0">No completed quizzes yet. Take a chapter or skill quiz to track scores here.</p>
          ) : (
            <div className="grid gap-3">
              {quiz_history.map((q) => (
                <div key={q.id} className="clean-row">
                  <div className="flex-1 min-w-[200px]">
                    <div className="flex items-center gap-2 flex-wrap">
                      <b>{q.title}</b>
                      <span className="clean-chip">
                        {q.quiz_type === 'chapter_quiz' ? 'Chapter Quiz' : 'Skill Rank Quiz'}
                      </span>
                      {q.assigned_tier && (
                        <span
                          className={`chip ${
                            q.assigned_tier === 'Advanced' ? 'ok' : q.assigned_tier === 'Intermediate' ? 'warn' : ''
                          }`}
                        >
                          {q.assigned_tier}
                        </span>
                      )}
                    </div>
                    <small className="mut block mt-0.5">
                      {new Date(q.completed_at).toLocaleString()}
                      {q.subject_label ? ` · ${q.subject_label}` : ''}
                      {q.skill_name ? ` · ${q.skill_name}` : ''}
                      {q.weak_topics?.length ? ` · Weak: ${q.weak_topics.join(', ')}` : ''}
                    </small>
                  </div>

                  <div className="flex items-center gap-2 flex-wrap">
                    <span className={`clean-chip ${q.accuracy_pct >= 70 ? 'ok' : q.accuracy_pct >= 45 ? 'warn' : 'bad'}`}>
                      {q.score}/{q.total} ({q.accuracy_pct}%)
                    </span>
                    <button type="button" className="btn s" onClick={() => openQuizReview(q.id)}>
                      Review Answers
                    </button>
                    <button type="button" className="btn s g" onClick={() => deleteQuiz(q.id)}>
                      Delete
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      <Modal open={!!reviewAttempt} onClose={() => setReviewAttempt(null)} title={reviewAttempt ? `Review · ${reviewAttempt.title}` : ''}>
        {reviewAttempt && (
          <div className="grid gap-3">
            <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] flex items-center justify-between gap-2 flex-wrap">
              <b>
                Score: {reviewAttempt.score}/{reviewAttempt.total} ({reviewAttempt.accuracy_pct}%)
              </b>
              {reviewAttempt.assigned_tier && <span className="chip ok">Rank: {reviewAttempt.assigned_tier}</span>}
            </div>
            {(reviewAttempt.details || []).map((d, i) => (
              <div key={i} className="p-2.5 rounded-lg border border-[var(--bd)] bg-[var(--pa)] text-xs grid gap-1">
                <b>
                  Q{i + 1}: {d.correct ? '✓ Correct' : '✗ Incorrect'} {d.tier ? `· ${d.tier}` : ''}
                </b>
                {d.prompt && <div className="font-semibold text-sm">{d.prompt}</div>}
                <div>
                  <b>Your answer:</b> {d.your_answer || 'Skipped'}
                </div>
                <div>{d.feedback}</div>
              </div>
            ))}
          </div>
        )}
      </Modal>
    </div>
  )
}
