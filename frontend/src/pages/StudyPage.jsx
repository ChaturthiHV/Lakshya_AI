import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { AIBox, Bar, Empty, Modal } from '../ui'

export function StudyPage() {
  const { user, meta, toast } = useApp()
  const [subjects, setSubjects] = useState([])
  const [detail, setDetail] = useState(null)
  const [aiOut, setAiOut] = useState(null)
  const [quiz, setQuiz] = useState(null)
  const [quizAns, setQuizAns] = useState({})
  const [quizRes, setQuizRes] = useState(null)
  const [doubtQ, setDoubtQ] = useState('')
  const [lang, setLang] = useState('Kannada')
  const [keepEng, setKeepEng] = useState(true)
  const [fullscreenUrl, setFullscreenUrl] = useState('')
  const [practicePaper, setPracticePaper] = useState(null)
  const [revision, setRevision] = useState(null)

  const load = async () => {
    if (!user) return
    const rows = await api('/api/student/academic/subjects')
    setSubjects(rows)
  }

  useEffect(() => {
    load()
  }, [user])

  const openSubject = async (id) => {
    setAiOut(null)
    setQuiz(null)
    setQuizRes(null)
    setPracticePaper(null)
    setRevision(null)
    const d = await api(`/api/student/academic/subjects/${id}`)
    setDetail(d)
  }

  const updateInputs = async (subId, patch) => {
    await api(`/api/student/academic/subjects/${subId}/inputs`, { method: 'PUT', body: patch })
    toast('Subject priority updated')
    load()
    if (detail?.id === subId) openSubject(subId)
  }

  const toggleMod = async (mod) => {
    await api(`/api/student/academic/subjects/${detail.id}/modules/toggle`, {
      method: 'PUT',
      body: { module_id: mod.id, completed: !mod.done },
    })
    openSubject(detail.id)
    load()
  }

  const runExplain = async (mod) => {
    setQuiz(null)
    setRevision(null)
    const res = await api('/api/student/academic/ai/explain', {
      method: 'POST',
      body: { module_id: mod.id, topic: mod.title },
    })
    setAiOut({ text: res.explanation, source: res.source, label: res.label, type: 'ai_answer' })
  }

  const runQuiz = async (mod) => {
    setAiOut(null)
    setQuizRes(null)
    setQuizAns({})
    const res = await api(`/api/student/academic/ai/quiz/${mod.id}`)
    setQuiz(res)
  }

  const submitQuiz = async () => {
    const res = await api('/api/student/academic/ai/quiz/submit', {
      method: 'POST',
      body: { module_id: quiz.module_id, answers: quizAns },
    })
    setQuizRes(res)
    toast(res.boost_note)
    load()
  }

  const runTranslate = async (mod) => {
    setQuiz(null)
    const res = await api('/api/student/academic/ai/translate', {
      method: 'POST',
      body: { module_id: mod.id, language: lang, keep_tech_terms: keepEng },
    })
    setAiOut({ text: res.translated_text, source: res.language, label: res.label, type: 'translation' })
  }

  const runDoubt = async (e) => {
    e.preventDefault()
    if (!doubtQ.trim()) return
    const res = await api('/api/student/academic/ai/doubt-chat', {
      method: 'POST',
      body: { subject_id: detail.id, question: doubtQ.trim() },
    })
    setAiOut({ text: res.answer, source: res.source, label: res.label, type: 'ai_answer' })
    setDoubtQ('')
  }

  const loadRevision = async (mod) => {
    const res = await api(`/api/student/academic/ai/revision-sheet/${mod.id}`)
    setRevision(res)
  }

  const loadPractice = async () => {
    const res = await api(`/api/student/academic/ai/practice-paper/${detail.id}`)
    setPracticePaper(res)
  }

  const bookmarkSubject = async (s) => {
    await api('/api/student/academic/bookmarks', {
      method: 'POST',
      body: { item_type: 'subject', item_id: s.id, title: `${s.code}: ${s.name}` },
    })
    toast('Bookmarked!')
  }

  if (!user) return <Empty t="Study" d="Sign in to view your auto-loaded subjects, Drive notes, AI quizzes, and question bank." />
  if (!subjects.length) return <Empty t="No subjects loaded" d="Ask your admin to publish subjects for your scheme and semester." />

  return (
    <div className="grid gap-6">
      <div className="grid g2">
        {subjects.map((s) => {
          const pct = s.modules_total ? Math.round((s.modules_done / s.modules_total) * 100) : 0
          return (
            <div key={s.id} className="card lift">
              <div className="flex justify-between items-start gap-2">
                <div>
                  <h3 className="mb-0">{s.name}</h3>
                  <small className="mut">
                    {s.code} · {s.credits} credits · Priority {s.priority_score}/10
                  </small>
                </div>
                <span className={`chip ${s.difficulty === 'Hard' ? 'bad' : s.difficulty === 'Easy' ? 'ok' : 'warn'}`}>
                  {s.difficulty}
                </span>
              </div>

              <div className="grid gap-2 my-3">
                <div className="flex justify-between text-xs mut">
                  <span>Priority score</span>
                  <span>{s.priority_score}/10</span>
                </div>
                <Bar pct={s.priority_score * 10} />
                <div className="flex justify-between text-xs mut">
                  <span>Modules completed</span>
                  <span>{pct}%</span>
                </div>
                <Bar pct={pct} color="var(--ok)" />
              </div>

              {s.skill_bridges?.length > 0 && (
                <div className="mb-3 flex flex-wrap gap-1">
                  {s.skill_bridges.map((b) => (
                    <span key={b.skill_id} className="chip car text-xs">
                      {b.label}
                    </span>
                  ))}
                </div>
              )}

              <div className="grid grid-cols-3 gap-2 my-3 text-xs font-semibold">
                <label>
                  Difficulty
                  <select value={s.difficulty} onChange={(e) => updateInputs(s.id, { difficulty: e.target.value })}>
                    <option>Easy</option>
                    <option>Medium</option>
                    <option>Hard</option>
                  </select>
                </label>
                <label>
                  Internal %
                  <input
                    type="number"
                    min={0}
                    max={100}
                    defaultValue={s.internal_marks ?? ''}
                    onBlur={(e) => e.target.value !== '' && updateInputs(s.id, { internal_marks: Number(e.target.value) })}
                  />
                </label>
                <label>
                  Exam date
                  <input
                    type="date"
                    value={s.exam_date || ''}
                    onChange={(e) => updateInputs(s.id, { exam_date: e.target.value })}
                  />
                </label>
              </div>

              <div className="flex gap-2">
                <button type="button" className="btn s" onClick={() => openSubject(s.id)}>
                  Open subject
                </button>
                <button type="button" className="btn s g" onClick={() => bookmarkSubject(s)}>
                  Bookmark
                </button>
              </div>
            </div>
          )
        })}
      </div>

      <Modal open={!!detail} onClose={() => setDetail(null)} title={detail ? `${detail.code} · ${detail.name}` : ''}>
        {detail && (
          <div className="grid gap-4">
            <p className="mut text-sm">{detail.description}</p>

            <div className="flex flex-wrap gap-2 items-center p-2 border-2 border-[var(--bd)] rounded-lg bg-[var(--bg)]">
              <span className="text-xs font-semibold">Translation language:</span>
              <select className="w-auto" value={lang} onChange={(e) => setLang(e.target.value)}>
                {(meta.languages || ['Kannada', 'Hindi', 'Tamil', 'Telugu', 'Malayalam']).map((l) => (
                  <option key={l}>{l}</option>
                ))}
              </select>
              <label className="flex items-center gap-1 text-xs font-semibold">
                <input type="checkbox" className="w-4 h-4" checked={keepEng} onChange={(e) => setKeepEng(e.target.checked)} />
                Keep tech terms in English
              </label>
              <button type="button" className="btn s g ml-auto" onClick={loadPractice}>
                Practice paper
              </button>
            </div>

            {detail.modules.map((m) => (
              <div key={m.id} className="p-3 border-2 border-[var(--bd)] rounded-xl grid gap-2">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <label className="flex items-center gap-2 font-semibold cursor-pointer">
                    <input type="checkbox" className="w-4 h-4" checked={m.done} onChange={() => toggleMod(m)} />
                    Module {m.module_number}: {m.title}
                  </label>
                  <div className="flex gap-1 flex-wrap">
                    <button type="button" className="btn s" onClick={() => runExplain(m)}>
                      Explain
                    </button>
                    <button type="button" className="btn s g" onClick={() => runQuiz(m)}>
                      Quiz
                    </button>
                    <button type="button" className="btn s g" onClick={() => runTranslate(m)}>
                      {lang}
                    </button>
                    <button type="button" className="btn s g" onClick={() => loadRevision(m)}>
                      Flashcards
                    </button>
                  </div>
                </div>

                {m.notes.map((n) => (
                  <div key={n.id} className="p-2 rounded-lg border border-[var(--ln)] bg-[var(--bg)]">
                    <div className="flex justify-between items-center gap-2 flex-wrap mb-2">
                      <span className="text-sm font-semibold">{n.title}</span>
                      <div className="flex gap-2">
                        <a className="btn s g" href={n.download_url} target="_blank" rel="noreferrer">
                          Download
                        </a>
                        <button type="button" className="btn s g" onClick={() => setFullscreenUrl(n.preview_url)}>
                          Fullscreen
                        </button>
                      </div>
                    </div>
                    <iframe
                      title={n.title}
                      src={n.preview_url}
                      className="w-full h-48 rounded border border-[var(--bd)] bg-white"
                    />
                    <small className="mut block mt-1">{n.diagram_note}</small>
                  </div>
                ))}

                {(detail.resources || [])
                  .filter((r) => r.kind === 'youtube_search' && r.module_number === m.module_number)
                  .map((r) => (
                    <a key={r.id} className="btn s g justify-start" href={r.open_url} target="_blank" rel="noreferrer">
                      YouTube: {r.title}
                    </a>
                  ))}

                {m.videos.map((v) => (
                  <div key={v.id} className="mt-1">
                    <div className="text-xs font-semibold mb-1">Video: {v.title}</div>
                    <iframe
                      title={v.title}
                      src={v.embed_url}
                      className="w-full h-44 rounded border border-[var(--bd)]"
                      allowFullScreen
                    />
                  </div>
                ))}
              </div>
            ))}

            {detail.resources && detail.resources.length > 0 && (
              <div className="p-3 border-2 border-[var(--bd)] rounded-xl grid gap-2">
                <h4 className="mb-0">More resources: question banks, papers, textbooks, lab files</h4>
                {Object.entries(
                  detail.resources.filter((r) => !(r.kind === 'youtube_search' && r.module_number)).reduce((acc, r) => {
                    ;(acc[r.kind] = acc[r.kind] || []).push(r)
                    return acc
                  }, {}),
                ).map(([kind, items]) => (
                  <div key={kind}>
                    <div className="text-xs font-semibold mb-1">
                      {{
                        notes: 'Notes (whole subject)',
                        question_bank: 'Question banks',
                        question_paper: 'Question papers / MQP',
                        textbook: 'Textbooks',
                        lab: 'Lab material',
                        syllabus: 'Syllabus',
                        resource_folder: 'Drive folders',
                        youtube_search: 'YouTube (search links)',
                      }[kind] || kind}
                    </div>
                    <div className="grid gap-1">
                      {items.map((r) => (
                        <div key={r.id} className="flex justify-between items-center gap-2 flex-wrap p-2 rounded-lg border border-[var(--ln)] bg-[var(--bg)]">
                          <span className="text-sm">
                            {r.title}
                            {r.module_number ? ` (Module ${r.module_number})` : ''}
                          </span>
                          <div className="flex gap-2">
                            {r.preview_url && (
                              <button type="button" className="btn s g" onClick={() => setFullscreenUrl(r.preview_url)}>
                                View
                              </button>
                            )}
                            <a className="btn s g" href={r.open_url} target="_blank" rel="noreferrer">
                              {r.link_type === 'folder' ? 'Open folder' : 'Open'}
                            </a>
                            {r.download_url && (
                              <a className="btn s g" href={r.download_url} target="_blank" rel="noreferrer">
                                Download
                              </a>
                            )}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            )}

            <form className="flex gap-2" onSubmit={runDoubt}>
              <input
                type="text"
                placeholder="Ask a doubt from this subject's saved notes..."
                value={doubtQ}
                onChange={(e) => setDoubtQ(e.target.value)}
              />
              <button className="btn s">Ask</button>
            </form>

            {aiOut && <AIBox text={aiOut.text} source={aiOut.source} label={aiOut.label} targetType={aiOut.type} />}

            {quiz && (
              <div className="p-3 border-2 border-[var(--bd)] rounded-xl grid gap-3 bg-[var(--bg)]">
                <div className="flex justify-between items-center">
                  <b>Module Quiz ({quiz.source})</b>
                  <span className="chip">{quiz.label}</span>
                </div>
                {quiz.questions.map((q) => (
                  <div key={q.id} className="grid gap-1">
                    <div className="text-sm font-semibold">{q.prompt}</div>
                    {q.q_type === 'mcq' ? (
                      q.options.map((opt) => (
                        <label key={opt} className="flex items-center gap-2 text-sm">
                          <input
                            type="radio"
                            name={`q-${q.id}`}
                            className="w-4 h-4"
                            checked={quizAns[q.id] === opt}
                            onChange={() => setQuizAns({ ...quizAns, [q.id]: opt })}
                          />
                          {opt}
                        </label>
                      ))
                    ) : (
                      <textarea
                        rows={2}
                        placeholder="Type short answer..."
                        value={quizAns[q.id] || ''}
                        onChange={(e) => setQuizAns({ ...quizAns, [q.id]: e.target.value })}
                      />
                    )}
                  </div>
                ))}
                <button type="button" className="btn s" onClick={submitQuiz}>
                  Submit quiz
                </button>
                {quizRes && (
                  <div className="ai text-sm">
                    <b>
                      Score: {quizRes.correct}/{quizRes.total} ({quizRes.accuracy}%)
                    </b>{' '}
                    — {quizRes.boost_note}
                  </div>
                )}
              </div>
            )}

            {revision && (
              <div className="p-3 border-2 border-[var(--bd)] rounded-xl grid gap-2">
                <b>Quick Revision Sheet: {revision.module_title}</b>
                <p className="text-sm mut">{revision.summary}</p>
                <div className="grid sm:grid-cols-2 gap-2">
                  {revision.flashcards.map((f, idx) => (
                    <div key={idx} className="p-2 rounded border border-[var(--bd)] bg-[var(--bg)] text-xs">
                      <b>{f.front}</b>
                      <p className="mut mt-1">{f.back}</p>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {practicePaper && (
              <div className="p-3 border-2 border-[var(--bd)] rounded-xl">
                <b>Mock Paper ({practicePaper.format})</b>
                <ul className="list-disc pl-5 mt-2 text-sm">
                  {practicePaper.questions.map((q, i) => (
                    <li key={i}>
                      Q{q.q_number}{q.part}: {q.text} <b>[{q.marks}M]</b>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {detail.question_bank.length > 0 && (
              <div>
                <h4>Question bank per module (with repeat counts)</h4>
                {detail.question_bank.map((grp) => (
                  <div key={grp.module_number} className="mt-2 p-2 rounded border border-[var(--ln)]">
                    <b className="text-sm">Module {grp.module_number}</b>
                    {grp.questions.map((q) => (
                      <div key={q.id} className="text-sm py-1 border-t border-dashed border-[var(--ln)] flex justify-between gap-2">
                        <span>
                          {q.text} <small className="mut">({q.topic})</small>
                        </span>
                        <span className="chip warn shrink-0">
                          {q.marks}M · repeated {q.repeat_count}x
                        </span>
                      </div>
                    ))}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>

      <Modal open={!!fullscreenUrl} onClose={() => setFullscreenUrl('')} title="Notes Viewer (Fullscreen)">
        <iframe title="Notes Fullscreen" src={fullscreenUrl} className="w-full h-[70vh] rounded border border-[var(--bd)] bg-white" />
      </Modal>
    </div>
  )
}
