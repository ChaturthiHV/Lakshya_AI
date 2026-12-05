import { useState } from 'react'

/**
 * Clean, non-congested 1-question-at-a-time quiz stepper supporting up to 30 questions,
 * progress map, fresh-question regeneration, and full answer review.
 */
export function QuizRunner({
  quiz,
  answers,
  setAnswers,
  result,
  busy = false,
  questionCount = 30,
  onChangeCount,
  onRefresh,
  onSubmit,
  onClose,
  submitLabel = 'Submit Quiz',
  renderStar,
  onPracticeWeak,
}) {
  const [step, setStep] = useState(0)
  const [showReview, setShowReview] = useState(false)
  const [wrongOnly, setWrongOnly] = useState(false)

  if (!quiz) return null
  const questions = quiz.questions || []
  const total = questions.length
  const safeIdx = Math.min(step, Math.max(0, total - 1))
  const currentQ = questions[safeIdx]
  const answeredCount = questions.filter((q) => {
    const val = answers[q.id] ?? answers[String(q.id)]
    return val !== undefined && String(val).trim() !== ''
  }).length

  const selectAnswer = (qId, val) => {
    setAnswers((prev) => ({ ...prev, [qId]: val }))
  }

  const handleRefresh = () => {
    setStep(0)
    setShowReview(false)
    onRefresh && onRefresh()
  }

  if (result) {
    const details = result.details || result.feedback || []
    const visibleDetails = wrongOnly ? details.filter((d) => !d.correct) : details
    const pct = result.accuracy ?? result.accuracy_pct ?? Math.round((result.correct / Math.max(1, result.total)) * 100)

    return (
      <div className="grid gap-4">
        <div className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)] grid gap-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div>
              <div className="text-xs font-bold uppercase tracking-wide mut">Quiz Completed</div>
              <h3 className="mb-0 text-2xl">
                Score: {result.correct}/{result.total} ({pct}%)
              </h3>
            </div>
            <div className="flex items-center gap-2 flex-wrap">
              {result.passed !== undefined && result.mode && (
                <span className={`chip ${result.passed ? 'ok' : 'warn'}`}>
                  {result.passed ? 'Passed' : 'Needs practice'}
                </span>
              )}
              <span className="clean-chip">Saved to History</span>
            </div>
          </div>

          {result.next_step && (
            <p
              className="text-sm font-semibold mb-0 p-2 rounded-lg border-2"
              style={{ borderColor: result.mode === 'verify' && !result.passed ? 'var(--bad, #f0436a)' : 'var(--ok)' }}
            >
              {result.mode === 'verify' && !result.passed ? '✗ ' : '✓ '}
              {result.next_step}
            </p>
          )}
          {result.boost_note && <p className="text-sm mut mb-0">{result.boost_note}</p>}

          {result.topic_breakdown?.length > 1 && (
            <div className="grid gap-2 pt-2 border-t border-dashed border-[var(--ln)]">
              <div className="text-xs font-bold uppercase tracking-wide mut">Score by topic</div>
              <div className="grid sm:grid-cols-2 gap-2">
                {result.topic_breakdown.map((t) => (
                  <div key={t.topic} className="p-2.5 rounded-lg border border-[var(--bd)] bg-[var(--pa)] text-xs">
                    <div className="flex justify-between gap-2 font-bold mb-1">
                      <span>{t.topic}</span>
                      <span>
                        {t.correct}/{t.total}
                      </span>
                    </div>
                    <div className="bar" style={{ height: 8 }}>
                      <i style={{ width: `${t.pct}%`, '--c': t.pct >= 70 ? 'var(--ok)' : t.pct >= 40 ? 'var(--ac2)' : 'var(--bad, #f0436a)' }} />
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {result.weak_topics?.length > 0 && (
            <div className="flex flex-wrap items-center gap-1.5 text-xs">
              <b>Focus on these topics:</b>
              {result.weak_topics.map((tp) => (
                <span key={tp} className="clean-chip bad">
                  {tp}
                </span>
              ))}
            </div>
          )}

          <div className="flex flex-wrap gap-2 pt-1">
            {onRefresh && (
              <button type="button" className="btn s" disabled={busy} onClick={handleRefresh}>
                {busy ? 'Generating...' : 'Retake with new AI questions'}
              </button>
            )}
            {onPracticeWeak && result.weak_topics?.length > 0 && (
              <button
                type="button"
                className="btn s"
                disabled={busy}
                onClick={() => {
                  setStep(0)
                  setShowReview(false)
                  onPracticeWeak(result.weak_topics)
                }}
              >
                Practice weak topics
              </button>
            )}
            <button type="button" className="btn s g" onClick={() => setShowReview((v) => !v)}>
              {showReview ? 'Hide Answer Review' : `Review Answers (${details.length})`}
            </button>
            {onClose && (
              <button type="button" className="btn s g ml-auto" onClick={onClose}>
                Done
              </button>
            )}
          </div>
        </div>

        {showReview && (
          <div className="grid gap-2">
            <div className="flex items-center justify-between gap-2">
              <b className="text-sm">Question-by-Question Review</b>
              <label className="flex items-center gap-1.5 text-xs font-semibold cursor-pointer">
                <input
                  type="checkbox"
                  className="w-4 h-4"
                  checked={wrongOnly}
                  onChange={(e) => setWrongOnly(e.target.checked)}
                />
                Show mistakes only
              </label>
            </div>
            {!visibleDetails.length && <p className="text-xs mut">No mistakes in this quiz — great job!</p>}
            {visibleDetails.map((d, idx) => (
              <div
                key={d.id || d.question_id || idx}
                className="p-3 rounded-lg border-2 border-[var(--bd)] bg-[var(--pa)] text-xs grid gap-1"
              >
                <div className="flex items-center justify-between gap-2">
                  <b>
                    {d.correct ? '✓ Correct' : '✗ Incorrect'}
                    {d.topic ? ` · ${d.topic}` : ''}
                  </b>
                </div>
                {d.prompt && <div className="font-semibold text-sm">{d.prompt}</div>}
                {d.your_answer !== undefined && (
                  <div className="mut">
                    <b>Your answer:</b> {d.your_answer || 'Skipped'}
                  </div>
                )}
                {!d.correct && d.correct_answer && (
                  <div>
                    <b>Correct answer:</b> {d.correct_answer}
                  </div>
                )}
                {d.feedback && <div className="mut">{d.feedback}</div>}
                {renderStar && d.prompt ? <div>{renderStar(d)}</div> : null}
              </div>
            ))}
          </div>
        )}
      </div>
    )
  }

  return (
    <div className="grid gap-4">
      <div className="flex items-center justify-between gap-2 flex-wrap p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)]">
        <div className="flex items-center gap-2 flex-wrap">
          <span className="clean-chip">{quiz.source || 'AI Generated'}</span>
          <span className="text-xs font-bold">
            Question {safeIdx + 1} of {total} · {answeredCount}/{total} answered
          </span>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          {onChangeCount && (
            <select
              className="w-auto text-xs"
              value={questionCount}
              disabled={busy}
              onChange={(e) => {
                setStep(0)
                onChangeCount(Number(e.target.value))
              }}
            >
              <option value={10}>10 Questions</option>
              <option value={20}>20 Questions</option>
              <option value={30}>30 Questions (Full)</option>
            </select>
          )}
          {onRefresh && (
            <button type="button" className="btn s g" disabled={busy} onClick={handleRefresh}>
              {busy ? 'Generating...' : 'New Questions'}
            </button>
          )}
        </div>
      </div>

      {/* Progress Bar + Compact Question Navigator */}
      <div className="grid gap-2">
        <div className="bar" style={{ height: 10 }}>
          <i style={{ width: `${Math.round(((safeIdx + 1) / Math.max(1, total)) * 100)}%`, '--c': 'var(--ac)' }} />
        </div>
        <div className="flex flex-wrap gap-1.5">
          {questions.map((q, idx) => {
            const isAns = Boolean((answers[q.id] ?? answers[String(q.id)] ?? '').toString().trim())
            const isCur = idx === safeIdx
            return (
              <button
                key={q.id}
                type="button"
                onClick={() => setStep(idx)}
                className="text-xs font-bold rounded px-2 py-1 border-2 transition-all cursor-pointer"
                style={{
                  borderColor: 'var(--bd)',
                  background: isCur ? 'var(--ink)' : isAns ? 'var(--ac2)' : 'var(--pa)',
                  color: isCur ? 'var(--pa)' : isAns ? '#0e1a4f' : 'var(--ink)',
                }}
              >
                {idx + 1}
              </button>
            )
          })}
        </div>
      </div>

      {/* Single Focused Question Card */}
      {currentQ && (
        <div className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--pa)] grid gap-3">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="clean-chip warn">
              Q{safeIdx + 1}/{total}
            </span>
            {currentQ.topic && <span className="clean-chip">{currentQ.topic}</span>}
          </div>

          <div className="text-base font-semibold leading-snug">{currentQ.prompt}</div>

          {currentQ.q_type === 'mcq' ? (
            <div className="grid gap-2">
              {(currentQ.options || []).map((opt) => {
                const picked = (answers[currentQ.id] ?? answers[String(currentQ.id)]) === opt
                return (
                  <button
                    key={opt}
                    type="button"
                    onClick={() => selectAnswer(currentQ.id, opt)}
                    className="text-left p-3 rounded-lg border-2 transition-all cursor-pointer text-sm font-medium flex items-center gap-2.5"
                    style={{
                      borderColor: 'var(--bd)',
                      background: picked ? 'var(--ac2)' : 'var(--bg)',
                      color: picked ? '#0e1a4f' : 'var(--ink)',
                      boxShadow: picked ? '3px 3px 0 var(--bd)' : 'none',
                    }}
                  >
                    <span
                      className="w-4 h-4 rounded-full border-2 flex-none grid place-items-center text-[10px] font-bold"
                      style={{
                        borderColor: picked ? '#0e1a4f' : 'var(--bd)',
                        background: picked ? '#0e1a4f' : 'transparent',
                        color: '#fff',
                      }}
                    >
                      {picked ? '✓' : ''}
                    </span>
                    <span>{opt}</span>
                  </button>
                )
              })}
            </div>
          ) : (
            <textarea
              rows={3}
              placeholder="Write your answer..."
              value={answers[currentQ.id] ?? answers[String(currentQ.id)] ?? ''}
              onChange={(e) => selectAnswer(currentQ.id, e.target.value)}
            />
          )}
        </div>
      )}

      {/* Step Navigation Footer */}
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <button
          type="button"
          className="btn s g"
          disabled={safeIdx === 0}
          onClick={() => setStep((s) => Math.max(0, s - 1))}
        >
          ← Previous
        </button>

        <div className="flex items-center gap-2">
          {safeIdx < total - 1 ? (
            <button
              type="button"
              className="btn s"
              onClick={() => setStep((s) => Math.min(total - 1, s + 1))}
            >
              Next Question →
            </button>
          ) : null}
          <button type="button" className="btn" disabled={busy} onClick={onSubmit}>
            {busy ? 'Grading...' : `${submitLabel} (${answeredCount}/${total})`}
          </button>
        </div>
      </div>
    </div>
  )
}
