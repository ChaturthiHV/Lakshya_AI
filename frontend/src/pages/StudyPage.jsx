import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { QuizRunner } from '../components/QuizRunner'
import { AIBox, Bar, CleanText, Empty, Modal } from '../ui'

const FLASHCARD_COLORS = [
  { name: 'Amber', frontBg: '#fff3bf', backBg: '#ffe066', tagBg: '#ffd43b', accent: '#9c4221' },
  { name: 'Mint', frontBg: '#d3f9d8', backBg: '#8ce99a', tagBg: '#69db7c', accent: '#087f5b' },
  { name: 'Sky', frontBg: '#dbe4ff', backBg: '#bac8ff', tagBg: '#91a7ff', accent: '#2b4acb' },
  { name: 'Coral', frontBg: '#ffe3e3', backBg: '#ffc9c9', tagBg: '#ffa8a8', accent: '#c92a2a' },
  { name: 'Lavender', frontBg: '#f3d9fa', backBg: '#eebefa', tagBg: '#e599f7', accent: '#862e9c' },
  { name: 'Peach', frontBg: '#ffe8cc', backBg: '#ffd8a8', tagBg: '#ffc078', accent: '#d9480f' },
  { name: 'Aqua', frontBg: '#c5f6fa', backBg: '#99e9f2', tagBg: '#66d9e8', accent: '#0b7285' },
  { name: 'Lime', frontBg: '#e9fac8', backBg: '#d8f5a2', tagBg: '#c0eb75', accent: '#5c940d' },
]

export function StudyPage() {
  const { user, meta, toast } = useApp()
  const [subjects, setSubjects] = useState([])
  const [detail, setDetail] = useState(null)
  const [activeModIdx, setActiveModIdx] = useState(0)
  const [tab, setTab] = useState(0) // 0: Notes, 1: AI Tutor & Flashcards, 2: Chapter Quiz, 3: Q Bank, 4: History
  const [aiMode, setAiMode] = useState('explain') // explain | flashcards | translate

  // Explain & Doubt
  const [customTopic, setCustomTopic] = useState('')
  const [doubtQ, setDoubtQ] = useState('')
  const [aiOut, setAiOut] = useState(null)
  const [aiBusy, setAiBusy] = useState(false)

  // Flashcards deck
  const [revision, setRevision] = useState(null)
  const [cardIdx, setCardIdx] = useState(0)
  const [cardFlipped, setCardFlipped] = useState(false)
  const [fcBusy, setFcBusy] = useState(false)

  // Translate
  const [lang, setLang] = useState('Kannada')
  const [keepEng, setKeepEng] = useState(true)

  // Notes inline preview toggle
  const [previewNoteId, setPreviewNoteId] = useState(null)
  const [fullscreenUrl, setFullscreenUrl] = useState('')

  // 30-Question Chapter Quiz
  const [quizCount, setQuizCount] = useState(30)
  const [quiz, setQuiz] = useState(null)
  const [quizAns, setQuizAns] = useState({})
  const [quizRes, setQuizRes] = useState(null)
  const [quizBusy, setQuizBusy] = useState(false)

  // Question Bank & History
  const [practicePaper, setPracticePaper] = useState(null)
  const [paperBusy, setPaperBusy] = useState(false)
  const [foundBank, setFoundBank] = useState(null) // question bank incl. questions found online
  const [bankBusy, setBankBusy] = useState(false)
  const [subHistory, setSubHistory] = useState(null)

  const load = async () => {
    if (!user) return
    const rows = await api('/api/student/academic/subjects')
    setSubjects(rows)
  }

  useEffect(() => {
    load()
  }, [user])

  const loadSubjectHistory = async (subjectId) => {
    try {
      const h = await api(`/api/student/history?subject_id=${subjectId}&limit=30`)
      setSubHistory(h)
    } catch {
      setSubHistory(null)
    }
  }

  const openSubject = async (id, keepModIdx = false) => {
    const d = await api(`/api/student/academic/subjects/${id}`)
    setDetail(d)
    if (!keepModIdx) {
      setActiveModIdx(0)
      setTab(0)
      setAiOut(null)
      setQuiz(null)
      setQuizRes(null)
      setRevision(null)
      setPracticePaper(null)
      setFoundBank(null)
      setPreviewNoteId(null)
    }
    loadSubjectHistory(id)
  }

  const selectChapter = (idx) => {
    setActiveModIdx(idx)
    setAiOut(null)
    setRevision(null)
    setCardIdx(0)
    setCardFlipped(false)
    setQuiz(null)
    setQuizRes(null)
    setQuizAns({})
    setPreviewNoteId(null)
  }

  const toggleMod = async (mod) => {
    await api(`/api/student/academic/subjects/${detail.id}/modules/toggle`, {
      method: 'PUT',
      body: { module_id: mod.id, completed: !mod.done },
    })
    openSubject(detail.id, true)
    load()
  }

  const runExplain = async (mod, topicText, refresh = false) => {
    const topic = (topicText || customTopic || mod.title).trim()
    if (!topic) return
    setAiBusy(true)
    try {
      const res = await api('/api/student/academic/ai/explain', {
        method: 'POST',
        body: { module_id: mod.id, topic, refresh },
      })
      setAiOut({ text: res.explanation, source: res.source, label: res.label, type: 'ai_answer', topic })
      loadSubjectHistory(detail.id)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setAiBusy(false)
    }
  }

  const runDoubt = async (e) => {
    e.preventDefault()
    if (!doubtQ.trim()) return
    setAiBusy(true)
    try {
      const res = await api('/api/student/academic/ai/doubt-chat', {
        method: 'POST',
        body: { subject_id: detail.id, question: doubtQ.trim() },
      })
      setAiOut({ text: res.answer, source: res.source, label: res.label, type: 'ai_answer', topic: doubtQ.trim() })
      setDoubtQ('')
      loadSubjectHistory(detail.id)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setAiBusy(false)
    }
  }

  const loadFlashcards = async (mod, refresh = false) => {
    setFcBusy(true)
    try {
      const res = await api(`/api/student/academic/ai/revision-sheet/${mod.id}?count=10&refresh=${refresh}`)
      setRevision(res)
      setCardIdx(0)
      setCardFlipped(false)
      loadSubjectHistory(detail.id)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setFcBusy(false)
    }
  }

  const runTranslate = async (mod) => {
    setAiBusy(true)
    try {
      const res = await api('/api/student/academic/ai/translate', {
        method: 'POST',
        body: { module_id: mod.id, language: lang, keep_tech_terms: keepEng },
      })
      setAiOut({ text: res.translated_text, source: res.language, label: res.label, type: 'translation' })
      loadSubjectHistory(detail.id)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setAiBusy(false)
    }
  }

  const startQuiz = async (mod, refresh = false, count = quizCount) => {
    setQuizBusy(true)
    setQuizRes(null)
    setQuizAns({})
    try {
      const res = await api(`/api/student/academic/ai/quiz/${mod.id}?count=${count}&refresh=${refresh}`)
      setQuiz(res)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const submitQuiz = async () => {
    if (!quiz) return
    setQuizBusy(true)
    try {
      const res = await api('/api/student/academic/ai/quiz/submit', {
        method: 'POST',
        body: { module_id: quiz.module_id, attempt_id: quiz.attempt_id, answers: quizAns },
      })
      setQuizRes(res)
      toast(res.boost_note)
      load()
      loadSubjectHistory(detail.id)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const loadPractice = async (refresh = false) => {
    setPaperBusy(true)
    try {
      const res = await api(`/api/student/academic/ai/practice-paper/${detail.id}?refresh=${refresh}`)
      setPracticePaper(res)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setPaperBusy(false)
    }
  }

  const findOnline = async () => {
    setBankBusy(true)
    try {
      const res = await api(`/api/student/academic/ai/find-past-questions/${detail.id}`)
      setFoundBank(res)
      if (!res.question_bank.some((g) => g.questions.length)) {
        toast('No past questions found online for this subject code.')
      }
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBankBusy(false)
    }
  }

  const bookmarkSubject = async (s) => {
    await api('/api/student/academic/bookmarks', {
      method: 'POST',
      body: { item_type: 'subject', item_id: s.id, title: `${s.code}: ${s.name}` },
    })
    toast('Bookmarked!')
  }

  if (!user) return <Empty t="Study" d="Sign in to view your subjects, AI notes tutor, 30-question chapter quizzes, and flashcards." />
  if (!subjects.length) return <Empty t="No subjects loaded" d="Ask your admin to publish subjects for your scheme and semester." />

  // Dedicated Subject Study Workspace (clean, spacious, non-congested)
  if (detail) {
    const mods = detail.modules || []
    const activeMod = mods[activeModIdx] || mods[0]
    const doneCount = mods.filter((m) => m.done).length
    const pct = mods.length ? Math.round((doneCount / mods.length) * 100) : 0
    const chapterQuestions = (foundBank?.question_bank || detail.question_bank || []).filter(
      (grp) => !activeMod || grp.module_number === activeMod.module_number
    )
    const cards = revision?.flashcards || []
    const activeCard = cards[cardIdx]

    return (
      <div className="grid gap-5">
        {/* Workspace Header */}
        <div className="card grid gap-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div className="flex items-center gap-3 flex-wrap">
              <button type="button" className="btn s g" onClick={() => setDetail(null)}>
                ← All Subjects
              </button>
              <div>
                <h2 className="mb-0 text-2xl">
                  {detail.code} · {detail.name}
                </h2>
                <small className="mut">
                  {detail.credits} credits · {doneCount}/{mods.length} chapters done ({pct}%)
                  {detail.exam_date ? ` · Next date: ${detail.exam_date}` : ''}
                </small>
              </div>
            </div>
            {detail.weak_topics?.length > 0 && (
              <div className="flex items-center gap-1.5 flex-wrap">
                <span className="text-xs font-bold mut">Focus topics:</span>
                {detail.weak_topics.slice(0, 4).map((w) => (
                  <span key={w} className="clean-chip bad">
                    {w}
                  </span>
                ))}
              </div>
            )}
          </div>
          <Bar pct={pct} color="var(--ok)" />

          {/* Clean Chapter Selector */}
          {mods.length > 0 && (
            <div className="flex items-center justify-between gap-2 flex-wrap pt-2 border-t border-dashed border-[var(--ln)]">
              <div className="flex flex-wrap gap-2">
                {mods.map((m, idx) => (
                  <button
                    key={m.id}
                    type="button"
                    onClick={() => selectChapter(idx)}
                    className={`branch-pill ${idx === activeModIdx ? 'on' : ''}`}
                  >
                    {m.done ? '✓ ' : ''}
                    Ch {m.module_number}: {m.title}
                  </button>
                ))}
              </div>
              {activeMod && (
                <label className="flex items-center gap-2 text-xs font-bold cursor-pointer px-2.5 py-1.5 rounded-lg border-2 border-[var(--bd)] bg-[var(--bg)]">
                  <input
                    type="checkbox"
                    className="w-4 h-4"
                    checked={activeMod.done}
                    onChange={() => toggleMod(activeMod)}
                  />
                  Mark Ch {activeMod.module_number} Done
                </label>
              )}
            </div>
          )}
        </div>

        {/* Clean 5-Tab Workspace Navigation */}
        <div className="tabs mb-0">
          {[
            '1. Notes & Videos',
            '2. AI Tutor & Flashcards',
            '3. Chapter Quiz (30 Qs)',
            '4. Question Bank & Paper',
            '5. Subject History',
          ].map((lbl, idx) => (
            <button key={lbl} type="button" className={tab === idx ? 'on' : ''} onClick={() => setTab(idx)}>
              {lbl}
            </button>
          ))}
        </div>

        {/* TAB 0: Notes & Videos for Active Chapter ONLY */}
        {tab === 0 && activeMod && (
          <div className="grid gap-4">
            <div className="card grid gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div>
                  <h3 className="mb-0">
                    Chapter {activeMod.module_number}: {activeMod.title}
                  </h3>
                  <small className="mut">
                    {activeMod.description || 'Review chapter notes, topics, and videos below.'}
                  </small>
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    className="btn s"
                    onClick={() => {
                      setTab(1)
                      setAiMode('explain')
                      runExplain(activeMod, activeMod.title)
                    }}
                  >
                    Explain Chapter with AI
                  </button>
                  <button
                    type="button"
                    className="btn s g"
                    onClick={() => {
                      setTab(1)
                      setAiMode('flashcards')
                      loadFlashcards(activeMod)
                    }}
                  >
                    Make Flashcards
                  </button>
                </div>
              </div>

              {(activeMod.topics || []).length > 0 && (
                <div className="flex flex-wrap gap-1.5 items-center">
                  <span className="text-xs font-bold mut">Topics:</span>
                  {activeMod.topics.map((tp) => (
                    <button
                      key={tp}
                      type="button"
                      className="branch-pill"
                      onClick={() => {
                        setTab(1)
                        setAiMode('explain')
                        setCustomTopic(tp)
                        runExplain(activeMod, tp)
                      }}
                    >
                      ✦ Explain {tp}
                    </button>
                  ))}
                </div>
              )}

              {!activeMod.notes?.length && !activeMod.videos?.length && (
                <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
                  No Drive notes or videos uploaded for Chapter {activeMod.module_number} yet. You can still use AI Tutor, Flashcards, and the 30-Question Quiz using syllabus topics!
                </div>
              )}

              {(activeMod.notes || []).map((n) => (
                <div key={n.id} className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2">
                  <div className="flex justify-between items-center gap-2 flex-wrap">
                    <div>
                      <b className="text-sm">{n.title}</b>
                      <small className="mut block">{n.diagram_note}</small>
                    </div>
                    <div className="flex gap-2 flex-wrap">
                      <button
                        type="button"
                        className="btn s g"
                        onClick={() => setPreviewNoteId(previewNoteId === n.id ? null : n.id)}
                      >
                        {previewNoteId === n.id ? 'Hide Preview' : 'Preview PDF'}
                      </button>
                      <button type="button" className="btn s g" onClick={() => setFullscreenUrl(n.preview_url)}>
                        Fullscreen
                      </button>
                      <a className="btn s" href={n.download_url} target="_blank" rel="noreferrer">
                        Download
                      </a>
                    </div>
                  </div>
                  {previewNoteId === n.id && (
                    <iframe
                      title={n.title}
                      src={n.preview_url}
                      className="w-full h-80 rounded border border-[var(--bd)] bg-white"
                    />
                  )}
                </div>
              ))}

              {(activeMod.videos || []).map((v) => (
                <div key={v.id} className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2">
                  <b className="text-sm">Video: {v.title}</b>
                  <iframe
                    title={v.title}
                    src={v.embed_url}
                    className="w-full h-60 rounded border border-[var(--bd)]"
                    allowFullScreen
                  />
                </div>
              ))}
            </div>

            {detail.resources && detail.resources.length > 0 && (
              <div className="card grid gap-2">
                <h4 className="mb-0">Additional Subject Resources</h4>
                <div className="grid sm:grid-cols-2 gap-2">
                  {detail.resources.map((r) => (
                    <div key={r.id} className="clean-row">
                      <div className="flex-1 min-w-[140px]">
                        <b className="text-sm block">{r.title}</b>
                        <small className="mut">
                          {r.kind.replace('_', ' ')}
                          {r.module_number ? ` · Ch ${r.module_number}` : ''}
                        </small>
                      </div>
                      <div className="flex gap-1.5">
                        {r.preview_url && (
                          <button type="button" className="btn s g" onClick={() => setFullscreenUrl(r.preview_url)}>
                            View
                          </button>
                        )}
                        <a className="btn s g" href={r.open_url} target="_blank" rel="noreferrer">
                          Open
                        </a>
                      </div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* TAB 1: AI Tutor & Interactive Flashcards */}
        {tab === 1 && activeMod && (
          <div className="card grid gap-4">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h3 className="mb-0">
                  AI Study Studio · Chapter {activeMod.module_number}: {activeMod.title}
                </h3>
                <small className="mut">Pick a mode below — every explanation, flashcard deck, and answer is saved to your History.</small>
              </div>
              <div className="flex gap-2">
                {[
                  ['explain', 'Explain & Doubt'],
                  ['flashcards', 'Flashcards'],
                  ['translate', 'Translate Notes'],
                ].map(([mKey, mLbl]) => (
                  <button
                    key={mKey}
                    type="button"
                    className={`btn s ${aiMode === mKey ? '' : 'g'}`}
                    onClick={() => {
                      setAiMode(mKey)
                      if (mKey === 'flashcards' && !revision) loadFlashcards(activeMod)
                    }}
                  >
                    {mLbl}
                  </button>
                ))}
              </div>
            </div>

            {aiMode === 'explain' && (
              <div className="grid gap-4">
                <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-3">
                  <div className="text-xs font-bold uppercase tracking-wide mut">
                    1. Pick a topic from Chapter {activeMod.module_number} notes or type your own
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {[activeMod.title, ...(activeMod.topics || [])].map((tp) => (
                      <button
                        key={tp}
                        type="button"
                        className="branch-pill"
                        disabled={aiBusy}
                        onClick={() => {
                          setCustomTopic(tp)
                          runExplain(activeMod, tp)
                        }}
                      >
                        {tp}
                      </button>
                    ))}
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <input
                      type="text"
                      className="flex-1 min-w-[200px]"
                      placeholder="Enter any topic from the notes to explain..."
                      value={customTopic}
                      onChange={(e) => setCustomTopic(e.target.value)}
                    />
                    <button
                      type="button"
                      className="btn s"
                      disabled={aiBusy}
                      onClick={() => runExplain(activeMod, customTopic)}
                    >
                      {aiBusy ? 'Thinking...' : 'Explain Topic'}
                    </button>
                    {aiOut?.topic && (
                      <button
                        type="button"
                        className="btn s g"
                        disabled={aiBusy}
                        onClick={() => runExplain(activeMod, aiOut.topic, true)}
                      >
                        Explain Differently
                      </button>
                    )}
                  </div>
                </div>

                <form className="flex flex-wrap gap-2" onSubmit={runDoubt}>
                  <input
                    type="text"
                    className="flex-1 min-w-[200px]"
                    placeholder={`Ask any doubt across ${detail.code} saved notes...`}
                    value={doubtQ}
                    onChange={(e) => setDoubtQ(e.target.value)}
                  />
                  <button className="btn s g" disabled={aiBusy}>
                    Ask Subject Doubt
                  </button>
                </form>

                {aiOut && <AIBox text={aiOut.text} source={aiOut.source} label={aiOut.label} targetType={aiOut.type} />}
              </div>
            )}

            {aiMode === 'flashcards' && (
              <div className="grid gap-4">
                <div className="flex items-center justify-between gap-2 flex-wrap">
                  <span className="clean-chip">
                    {cards.length ? `Card ${cardIdx + 1} of ${cards.length}` : 'AI Flashcard Deck'}
                  </span>
                  <button
                    type="button"
                    className="btn s"
                    disabled={fcBusy}
                    onClick={() => loadFlashcards(activeMod, true)}
                  >
                    {fcBusy ? 'Generating Flashcards...' : 'Generate Fresh Flashcards'}
                  </button>
                </div>

                {revision?.summary && (
                  <div className="p-3 rounded-lg border border-[var(--ln)] bg-[var(--bg)] text-sm">
                    <b>Chapter Quick Summary:</b> {revision.summary}
                  </div>
                )}

                {activeCard ? (
                  (() => {
                    const cardTheme = FLASHCARD_COLORS[cardIdx % FLASHCARD_COLORS.length]
                    return (
                      <div className="grid gap-4">
                        {/* Colorful Card Jump Pills */}
                        <div className="flex flex-wrap gap-1.5">
                          {cards.map((c, idx) => {
                            const th = FLASHCARD_COLORS[idx % FLASHCARD_COLORS.length]
                            const isCur = idx === cardIdx
                            return (
                              <button
                                key={c.id || idx}
                                type="button"
                                onClick={() => {
                                  setCardIdx(idx)
                                  setCardFlipped(false)
                                }}
                                className="px-2.5 py-1 rounded-lg border-2 text-xs font-bold cursor-pointer transition-transform"
                                style={{
                                  borderColor: '#0e1a4f',
                                  background: isCur ? th.backBg : th.frontBg,
                                  color: '#0e1a4f',
                                  transform: isCur ? 'translateY(-2px)' : 'none',
                                  boxShadow: isCur ? '3px 3px 0 #0e1a4f' : 'none',
                                }}
                              >
                                #{idx + 1}
                              </button>
                            )
                          })}
                        </div>

                        {/* Vibrant Active Flip Card */}
                        <button
                          type="button"
                          onClick={() => setCardFlipped((f) => !f)}
                          className="p-6 border-2 rounded-2xl text-left transition-all cursor-pointer min-h-[210px] flex flex-col justify-between"
                          style={{
                            borderColor: '#0e1a4f',
                            background: cardFlipped ? cardTheme.backBg : cardTheme.frontBg,
                            color: '#0e1a4f',
                            boxShadow: '6px 6px 0 #0e1a4f',
                          }}
                        >
                          <div className="flex items-center justify-between gap-2 w-full flex-wrap">
                            <span
                              className="px-2.5 py-1 rounded-md border-2 text-xs font-bold"
                              style={{ borderColor: '#0e1a4f', background: cardTheme.tagBg, color: '#0e1a4f' }}
                            >
                              {cardFlipped ? '✓ Answer / Explanation' : `Card ${cardIdx + 1} · Click to Flip`}
                            </span>
                            {activeCard.topic && (
                              <span
                                className="px-2.5 py-1 rounded-md border text-xs font-bold"
                                style={{ borderColor: '#0e1a4f', background: 'rgba(255,255,255,0.65)', color: '#0e1a4f' }}
                              >
                                {activeCard.topic}
                              </span>
                            )}
                          </div>
                          <div className="text-lg font-bold my-4 leading-snug" style={{ color: '#0e1a4f' }}>
                            {cardFlipped ? activeCard.back : activeCard.front}
                          </div>
                          <div className="text-xs font-semibold" style={{ color: cardTheme.accent }}>
                            {cardFlipped && activeCard.tip ? `Tip: ${activeCard.tip}` : 'Tap anywhere on card to reveal the answer'}
                          </div>
                        </button>

                        <div className="flex items-center justify-between gap-2">
                          <button
                            type="button"
                            className="btn s g"
                            disabled={cardIdx === 0}
                            onClick={() => {
                              setCardIdx((i) => Math.max(0, i - 1))
                              setCardFlipped(false)
                            }}
                          >
                            ← Previous Card
                          </button>
                          <button
                            type="button"
                            className="btn s g"
                            onClick={() => setCardFlipped((f) => !f)}
                          >
                            Flip Card
                          </button>
                          <button
                            type="button"
                            className="btn s"
                            disabled={cardIdx >= cards.length - 1}
                            onClick={() => {
                              setCardIdx((i) => Math.min(cards.length - 1, i + 1))
                              setCardFlipped(false)
                            }}
                          >
                            Next Card →
                          </button>
                        </div>
                      </div>
                    )
                  })()
                ) : (
                  <div className="p-4 rounded-xl border-2 border-dashed border-[var(--ln)] text-sm mut">
                    {fcBusy ? 'Building colorful flashcards from your chapter notes...' : 'Click "Generate Fresh Flashcards" above to start.'}
                  </div>
                )}
              </div>
            )}

            {aiMode === 'translate' && (
              <div className="grid gap-3">
                <div className="flex flex-wrap gap-3 items-center p-3 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)]">
                  <span className="text-xs font-bold">Language:</span>
                  <select className="w-auto" value={lang} onChange={(e) => setLang(e.target.value)}>
                    {(meta.languages || ['Kannada', 'Hindi', 'Tamil', 'Telugu', 'Malayalam']).map((l) => (
                      <option key={l}>{l}</option>
                    ))}
                  </select>
                  <label className="flex items-center gap-1.5 text-xs font-semibold cursor-pointer">
                    <input
                      type="checkbox"
                      className="w-4 h-4"
                      checked={keepEng}
                      onChange={(e) => setKeepEng(e.target.checked)}
                    />
                    Keep technical terms in English
                  </label>
                  <button type="button" className="btn s ml-auto" disabled={aiBusy} onClick={() => runTranslate(activeMod)}>
                    {aiBusy ? 'Translating...' : `Translate Chapter ${activeMod.module_number}`}
                  </button>
                </div>
                {aiOut && <AIBox text={aiOut.text} source={aiOut.source} label={aiOut.label} targetType={aiOut.type} />}
              </div>
            )}
          </div>
        )}

        {/* TAB 2: 30-Question Dynamic Chapter Quiz */}
        {tab === 2 && activeMod && (
          <div className="card grid gap-4">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h3 className="mb-0">
                  Chapter {activeMod.module_number} Quiz · {activeMod.title}
                </h3>
                <small className="mut">
                  Up to 30 AI-generated questions from your chapter notes. Questions automatically change on every retake!
                </small>
              </div>
            </div>

            {!quiz ? (
              <div className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)] grid gap-3">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="grid gap-1">
                    <b>Ready to test Chapter {activeMod.module_number}?</b>
                    <small className="mut">
                      Pick question count (30 recommended for full chapter coverage). Scores & weak topics are saved automatically.
                    </small>
                  </div>
                  <div className="flex items-center gap-2 flex-wrap">
                    <select
                      className="w-auto"
                      value={quizCount}
                      onChange={(e) => setQuizCount(Number(e.target.value))}
                    >
                      <option value={10}>10 Questions (Quick)</option>
                      <option value={20}>20 Questions</option>
                      <option value={30}>30 Questions (Full Chapter)</option>
                    </select>
                    <button
                      type="button"
                      className="btn"
                      disabled={quizBusy}
                      onClick={() => startQuiz(activeMod, false, quizCount)}
                    >
                      {quizBusy ? 'Preparing 30 Questions...' : `Start ${quizCount}-Question Quiz`}
                    </button>
                  </div>
                </div>
              </div>
            ) : (
              <QuizRunner
                quiz={quiz}
                answers={quizAns}
                setAnswers={setQuizAns}
                result={quizRes}
                busy={quizBusy}
                questionCount={quizCount}
                onChangeCount={(n) => {
                  setQuizCount(n)
                  startQuiz(activeMod, true, n)
                }}
                onRefresh={() => startQuiz(activeMod, true, quizCount)}
                onSubmit={submitQuiz}
                onClose={() => {
                  setQuiz(null)
                  setQuizRes(null)
                }}
              />
            )}
          </div>
        )}

        {/* TAB 3: Question Bank & Mock Paper */}
        {tab === 3 && (
          <div className="grid gap-5">
            <div className="card grid gap-3">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div>
                  <h3 className="mb-0">Mock Paper</h3>
                  <small className="mut">
                    Built from past question papers for {detail.code}. If none are uploaded, Lakshya searches for them by subject code.
                  </small>
                </div>
                <div className="flex gap-2">
                  {practicePaper?.sections?.length > 0 && (
                    <button type="button" className="btn s g" disabled={paperBusy} onClick={() => loadPractice(true)}>
                      Search again
                    </button>
                  )}
                  <button type="button" className="btn s" disabled={paperBusy} onClick={() => loadPractice(false)}>
                    {paperBusy ? 'Preparing paper...' : practicePaper ? 'Regenerate' : 'Generate Mock Paper'}
                  </button>
                </div>
              </div>

              {practicePaper && !practicePaper.sections.length && (
                <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">{practicePaper.note}</div>
              )}

              {practicePaper?.sections?.length > 0 && (
                <div className="grid gap-4">
                  <div className="p-3 rounded-lg bg-[var(--bg)] border border-[var(--ln)] text-sm grid gap-1">
                    <b>
                      {practicePaper.code} · {practicePaper.subject} · {practicePaper.total_marks} marks
                    </b>
                    <span className="mut">{practicePaper.format}</span>
                    {practicePaper.note && <span className="mut">{practicePaper.note}</span>}
                  </div>

                  {practicePaper.sections.map((sec) => (
                    <div key={sec.module_number} className="grid gap-2">
                      <b className="text-sm uppercase tracking-wide">
                        Module {sec.module_number}
                        {sec.title ? ` · ${sec.title}` : ''}
                      </b>
                      {sec.choices.map((ch, ci) => (
                        <div key={ch.label} className="grid gap-2">
                          {ci > 0 && <div className="text-center text-xs font-bold mut">— OR —</div>}
                          <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2">
                            <div className="flex justify-between text-sm font-bold">
                              <span>{ch.label}</span>
                              <span>{ch.marks} marks</span>
                            </div>
                            {ch.parts.map((pt, pi) => (
                              <div key={pi} className="text-sm flex justify-between gap-3">
                                <span>
                                  <span className="mut">{String.fromCharCode(97 + pi)}) </span>
                                  {pt.text}
                                </span>
                                <span className="shrink-0 mut">[{pt.marks}M]</span>
                              </div>
                            ))}
                          </div>
                        </div>
                      ))}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card grid gap-3">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div>
                  <h3 className="mb-0">Question Bank · Chapter {activeMod?.module_number}</h3>
                  <small className="mut">Real questions from past papers, most repeated first.</small>
                </div>
                <button type="button" className="btn s g" disabled={bankBusy} onClick={findOnline}>
                  {bankBusy ? 'Searching...' : 'Find more online'}
                </button>
              </div>

              {foundBank?.web_count > 0 && (
                <small className="mut">
                  Includes {foundBank.web_count} question(s) found online by subject code {detail.code}. Verify against your official papers.
                </small>
              )}

              {chapterQuestions.some((g) => g.questions.length) ? (
                chapterQuestions.map((grp) =>
                  grp.questions.map((q) => (
                    <div key={q.id} className="clean-row">
                      <span className="flex-1 text-sm">
                        {q.text} <small className="mut">({q.topic})</small>
                      </span>
                      <span className="clean-chip shrink-0">
                        {q.marks}M{q.repeat_count > 1 ? ` · repeated ${q.repeat_count}x` : ''}
                      </span>
                    </div>
                  ))
                )
              ) : (
                <p className="mut text-sm mb-0">
                  No past questions stored for this chapter. Tap &quot;Find more online&quot; to search by subject code.
                </p>
              )}
            </div>
          </div>
        )}

        {/* TAB 4: Subject AI & Quiz History */}
        {tab === 4 && (
          <div className="grid gap-4">
            <div className="card grid gap-3">
              <h3 className="mb-0">Chapter Quiz Scores ({subHistory?.quiz_history?.length || 0})</h3>
              {!subHistory?.quiz_history?.length ? (
                <p className="text-sm mut mb-0">No completed chapter quizzes for {detail.code} yet.</p>
              ) : (
                <div className="grid gap-2">
                  {subHistory.quiz_history.map((qh) => (
                    <div key={qh.id} className="clean-row">
                      <div>
                        <b>{qh.title}</b>
                        <small className="mut block">
                          {new Date(qh.completed_at).toLocaleString()} · {qh.source}
                        </small>
                      </div>
                      <span className={`clean-chip ${qh.accuracy_pct >= 70 ? 'ok' : qh.accuracy_pct >= 45 ? 'warn' : 'bad'}`}>
                        {qh.score}/{qh.total} ({qh.accuracy_pct}%)
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="card grid gap-3">
              <h3 className="mb-0">Saved AI Explanations, Flashcards & Doubts ({subHistory?.ai_history?.length || 0})</h3>
              {!subHistory?.ai_history?.length ? (
                <p className="text-sm mut mb-0">Nothing asked yet — try Explain, Flashcards, or Ask Doubt.</p>
              ) : (
                <div className="grid gap-2">
                  {subHistory.ai_history.map((ah) => (
                    <div key={ah.id} className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-1">
                      <div className="flex items-center justify-between gap-2 flex-wrap">
                        <b className="text-sm">{ah.title}</b>
                        <span className="clean-chip">{ah.feature}</span>
                      </div>
                      <small className="mut">{new Date(ah.created_at).toLocaleString()}</small>
                      <CleanText text={ah.response_text} className="text-sm mt-1 leading-relaxed" />
                    </div>
                  ))}
                </div>
              )}
            </div>
          </div>
        )}

        <Modal open={!!fullscreenUrl} onClose={() => setFullscreenUrl('')} title="Notes Viewer (Fullscreen)">
          <iframe title="Notes Fullscreen" src={fullscreenUrl} className="w-full h-[70vh] rounded border border-[var(--bd)] bg-white" />
        </Modal>
      </div>
    )
  }

  // Subject Grid View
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
                    {s.code} · {s.credits} credits
                  </small>
                </div>
                <span className={`chip ${s.priority >= 8 ? 'bad' : s.priority >= 5 ? 'warn' : 'ok'}`}>
                  Priority {s.priority}/10
                </span>
              </div>

              <div className="grid gap-2 my-3">
                <div className="flex justify-between text-xs mut">
                  <span>Priority (set by admin)</span>
                  <span>{s.priority}/10</span>
                </div>
                <Bar pct={s.priority * 10} />
                <div className="flex justify-between text-xs mut">
                  <span>Chapters completed</span>
                  <span>
                    {s.modules_done}/{s.modules_total} ({pct}%)
                  </span>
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

              <div className="flex gap-2">
                <button type="button" className="btn s" onClick={() => openSubject(s.id)}>
                  Open Study Workspace →
                </button>
                <button type="button" className="btn s g" onClick={() => bookmarkSubject(s)}>
                  Bookmark
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
