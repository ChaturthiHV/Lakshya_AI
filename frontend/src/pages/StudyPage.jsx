import { useLocation, useNavigate } from 'react-router-dom'
import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { QuizRunner } from '../components/QuizRunner'
import { ChapterHistory } from '../components/ChapterHistory'
import { StarButton } from '../components/StarButton'
import { StarredPanel } from '../components/StarredPanel'
import { AIBox, AIStatus, Bar, CleanText, Empty, ExplainCard, Icon, Modal } from '../ui'

const CARD_TYPE_LABEL = {
  qa: 'Question',
  cloze: 'Fill the blank',
  compare: 'Compare',
  why: 'Why?',
  predict: 'Predict',
  mnemonic: 'Memory trick',
}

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

const CHAPTER_TONES = [
  { bg: '#e3ebff', bd: '#2f4bff' },
  { bg: '#dcf8ec', bd: '#00a86b' },
  { bg: '#fff4c2', bd: '#d99a00' },
  { bg: '#ffe3ec', bd: '#f0436a' },
  { bg: '#ece3ff', bd: '#7a4dff' },
  { bg: '#d6f5f8', bd: '#0aa3b5' },
]

// label, tab index, and (for the AI tab) which mode it opens
const CHAPTER_TABS = [
  { label: 'Notes & Videos', tab: 0 },
  { label: 'Ask AI (Doubts)', tab: 1, mode: 'explain' },
  { label: 'Flashcards', tab: 1, mode: 'flashcards' },
  { label: 'Quiz', tab: 2 },
  { label: 'Chapter History', tab: 4 },
  { label: 'Starred', tab: 5 },
]

export function StudyPage() {
  const { user, toast } = useApp()
  const location = useLocation()
  const navigate = useNavigate()
  const [subjects, setSubjects] = useState([])
  const [detail, setDetail] = useState(null)
  const [activeModIdx, setActiveModIdx] = useState(0)
  const [inChapter, setInChapter] = useState(false) // false: chapter list of the subject, true: inside one chapter
  const [subTab, setSubTab] = useState('chapters') // chapters | bank | starred | quizhist | cardhist (subject level)
  const [tab, setTab] = useState(0) // inside a chapter: 0 Notes, 1 Ask AI / Flashcards, 2 Quiz, 4 Chapter History, 5 Starred
  const [aiMode, setAiMode] = useState('explain') // explain | flashcards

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

  // Notes inline preview toggle
  // AI explanation of an additional resource (or of the whole subject, for labs, projects and NSS/Yoga)
  const [resOut, setResOut] = useState(null)
  const [resBusy, setResBusy] = useState('')
  const [subjectTopic, setSubjectTopic] = useState('')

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
  const [mockHist, setMockHist] = useState(null) // saved mock papers of this subject
  const [histBusy, setHistBusy] = useState(false)
  const [scanInfo, setScanInfo] = useState(null) // question papers scanned ahead of time

  // Custom Mini/Major project details + continuous AI mentor chat
  const [projEditOpen, setProjEditOpen] = useState(false)
  const [projForm, setProjForm] = useState({ title: '', problem_statement: '', description: '', skills: '' })
  const [projSaving, setProjSaving] = useState(false)
  const [projChat, setProjChat] = useState([])
  const [projMsg, setProjMsg] = useState('')
  const [projChatBusy, setProjChatBusy] = useState(false)

  const load = async () => {
    if (!user) return
    const rows = await api('/api/student/academic/subjects')
    setSubjects(rows)
  }

  useEffect(() => {
    load()
  }, [user])

  const openSubject = async (id, keepModIdx = false) => {
    const d = await api(`/api/student/academic/subjects/${id}`)
    setDetail(d)
    setProjChat(Array.isArray(d.project_chat) ? d.project_chat : [])
    const cp = d.connected_project
    setProjForm({
      title: cp?.title || '',
      problem_statement: cp?.problem_statement || '',
      description: cp?.description || '',
      skills: Array.isArray(cp?.skills) ? cp.skills.join(', ') : '',
    })
    setScanInfo(null)
    if (d.question_bank_available) {
      api(`/api/student/academic/ai/scan-papers/${d.id}`).then(setScanInfo).catch(() => {}) // warm up so the mock paper is instant
    }
    if (!keepModIdx) {
      setInChapter(false)
      setSubTab(d.modules?.length ? 'chapters' : 'resources')
      setProjEditOpen(false)
      setProjMsg('')
      setResOut(null)
      setSubjectTopic('')
      setActiveModIdx(0)
      setTab(0)
      setAiOut(null)
      setQuiz(null)
      setQuizRes(null)
      setRevision(null)
      setPracticePaper(null)
      setFoundBank(null)
      setMockHist(null)
      setPreviewNoteId(null)
    }
    return d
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

  const enterChapter = (idx) => {
    selectChapter(idx)
    setInChapter(true)
    setTab(0)
    setAiMode('explain')
    setCustomTopic('')
    setDoubtQ('')
    setRevision(null)
  }

  // Opened from the top-bar search: /study?subject=1&module=2 or &view=papers
  useEffect(() => {
    const p = new URLSearchParams(location.search)
    const subjectId = Number(p.get('subject'))
    if (!user || !subjectId) return
    openSubject(subjectId)
      .then((d) => {
        const idx = (d.modules || []).findIndex((m) => m.id === Number(p.get('module')))
        if (idx >= 0) enterChapter(idx)
        else if (p.get('view') === 'papers' && d.question_bank_available) setSubTab('papers')
      })
      .catch((ex) => toast(ex.message))
  }, [user, location.key])

  const disconnectProject = async () => {
    if (!detail) return
    try {
      await api(`/api/student/academic/subjects/${detail.id}/connect-project`, { method: 'DELETE' })
      toast('Disconnected project from this subject.')
      setProjEditOpen(false)
      openSubject(detail.id, true)
      load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const saveCustomProject = async (e) => {
    e.preventDefault()
    if (!detail || !projForm.title.trim()) return
    setProjSaving(true)
    try {
      const skillsArr = projForm.skills.split(',').map((s) => s.trim()).filter(Boolean)
      const cp = detail.connected_project?.custom ? detail.connected_project : null
      await api(`/api/student/academic/subjects/${detail.id}/connect-project`, {
        method: 'POST',
        body: {
          title: projForm.title.trim(),
          problem_statement: projForm.problem_statement.trim(),
          description: projForm.description.trim(),
          skills: skillsArr.length ? skillsArr : (cp?.skills || []),
          provider: cp?.provider || 'Custom Idea',
          url: cp?.url || '',
          level: cp?.level || '',
          duration: cp?.duration || '',
          hours: cp?.hours || 0,
          milestones: cp?.milestones || [],
          custom: true,
        },
      })
      toast('Project saved!')
      setProjEditOpen(false)
      openSubject(detail.id, true)
      load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setProjSaving(false)
    }
  }

  const sendProjectChat = async (questionText) => {
    const msg = (questionText ?? projMsg).trim()
    if (!detail || msg.length < 2) return
    setProjChatBusy(true)
    try {
      const res = await api(`/api/student/academic/subjects/${detail.id}/project-chat`, {
        method: 'POST',
        body: { message: msg },
      })
      setProjChat(res.history || [])
      if (!questionText) setProjMsg('')
    } catch (ex) {
      toast(ex.message)
    } finally {
      setProjChatBusy(false)
    }
  }

  const clearProjectChat = async () => {
    if (!detail || !window.confirm('Clear this AI Project Guide chat?')) return
    try {
      await api(`/api/student/academic/subjects/${detail.id}/project-chat`, { method: 'DELETE' })
      setProjChat([])
      toast('Guide chat cleared.')
    } catch (ex) {
      toast(ex.message)
    }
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
      setAiOut({ ...res, text: res.explanation, type: 'ai_answer', topic })
    } catch (ex) {
      toast(ex.message)
    } finally {
      setAiBusy(false)
    }
  }

  // rsc = one additional resource; null = the whole subject
  const runResourceExplain = async (rsc, topicText = '', refresh = false) => {
    const key = rsc ? `r${rsc.id}` : 'subject'
    setResBusy(key)
    try {
      const res = await api('/api/student/academic/ai/explain-resource', {
        method: 'POST',
        body: { subject_id: detail.id, resource_id: rsc?.id ?? null, topic: (topicText || '').trim() || null, refresh },
      })
      setResOut({ ...res, text: res.explanation, type: 'ai_answer', rsc, title: rsc?.title || detail.name })
      setTimeout(() => document.getElementById('res-ai-out')?.scrollIntoView({ behavior: 'smooth', block: 'nearest' }), 80)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setResBusy('')
    }
  }

  const runDoubt = async (e) => {
    e.preventDefault()
    if (!doubtQ.trim()) return
    setAiBusy(true)
    try {
      const res = await api('/api/student/academic/ai/doubt-chat', {
        method: 'POST',
        body: { subject_id: detail.id, module_id: detail.modules?.[activeModIdx]?.id, question: doubtQ.trim() },
      })
      setAiOut({ ...res, text: res.answer, explanation: res.answer, type: 'ai_answer', topic: doubtQ.trim() })
      setDoubtQ('')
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
    } catch (ex) {
      toast(ex.message)
    } finally {
      setFcBusy(false)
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
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const loadMockHistory = async () => {
    setHistBusy(true)
    try {
      setMockHist(await api(`/api/student/academic/ai/mock-papers/${detail.id}`))
    } catch (ex) {
      toast(ex.message)
    } finally {
      setHistBusy(false)
    }
  }

  const openSavedPaper = async (id) => {
    try {
      const paper = await api(`/api/student/academic/ai/mock-papers/item/${id}`)
      setPracticePaper(paper)
      setSubTab('papers')
    } catch (ex) {
      toast(ex.message)
    }
  }

  const deleteSavedPaper = async (id) => {
    try {
      await api(`/api/student/academic/ai/mock-papers/item/${id}`, { method: 'DELETE' })
      setMockHist((h) => (h || []).filter((x) => x.id !== id))
    } catch (ex) {
      toast(ex.message)
    }
  }

  // Save as PDF: opens a clean printable copy; choose "Save as PDF" in the print dialog.
  const downloadPaperPdf = (paper) => {
    const esc = (t) => String(t ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    const body = (paper.sections || [])
      .map(
        (sec) =>
          `<h3>Module ${sec.module_number}${sec.title ? ' · ' + esc(sec.title) : ''}</h3>` +
          sec.choices
            .map(
              (ch, ci) =>
                (ci > 0 ? '<p class="or">— OR —</p>' : '') +
                `<div class="q"><div class="qh"><b>${esc(ch.label)}</b><b>${ch.marks} marks</b></div>` +
                ch.parts
                  .map((pt, pi) => `<div class="p"><span>${String.fromCharCode(97 + pi)}) ${esc(pt.text)}</span><span>[${pt.marks}M]</span></div>`)
                  .join('') +
                '</div>',
            )
            .join(''),
      )
      .join('')
    const w = window.open('', '_blank')
    if (!w) {
      toast('Allow pop-ups to save the paper as PDF.')
      return
    }
    w.document.write(
      `<!doctype html><html><head><title>${esc(paper.code)} Mock Paper</title><style>
      body{font-family:Georgia,serif;margin:32px;color:#111}
      h1{font-size:20px;text-align:center;margin:0}.sub{text-align:center;font-size:13px;margin:4px 0 18px}
      h3{font-size:14px;border-bottom:1px solid #999;padding-bottom:3px;margin:20px 0 8px;text-transform:uppercase}
      .q{border:1px solid #bbb;padding:10px;border-radius:6px;margin:6px 0;break-inside:avoid}
      .qh,.p{display:flex;justify-content:space-between;gap:16px;font-size:13px;margin:3px 0}
      .or{text-align:center;font-weight:bold;font-size:12px;margin:4px 0}
      </style></head><body>
      <h1>${esc(paper.code)} · ${esc(paper.subject)}</h1>
      <div class="sub">Question Paper · Max marks: ${paper.total_marks}<br/>${esc(paper.format || '')}</div>
      ${body}</body></html>`,
    )
    w.document.close()
    w.focus()
    setTimeout(() => w.print(), 400)
  }

  const loadPractice = async (refresh = false, mode = 'auto') => {
    setPaperBusy(true)
    try {
      const res = await api(`/api/student/academic/ai/practice-paper/${detail.id}?refresh=${refresh}&mode=${mode}&t=${Date.now()}`)
      setPracticePaper(res)
      if (res.history_id) setMockHist(null) // reload the history list next time it is opened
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

  if (!user) return <Empty t="Study" d="Sign in to view your subjects, AI notes tutor, 30-question chapter quizzes, and flashcards." />
  if (!subjects.length) return <Empty t="No subjects loaded" d="Ask your admin to publish subjects for your scheme and semester." />

  // Dedicated Subject Study Workspace (clean, spacious, non-congested)
  if (detail) {
    const mods = detail.modules || []
    const activeMod = mods[activeModIdx] || mods[0]
    const doneCount = mods.filter((m) => m.done).length
    const pct = mods.length ? Math.round((doneCount / mods.length) * 100) : 0
    const chapterQuestions = foundBank?.question_bank || detail.question_bank || []
    const cards = revision?.flashcards || []
    const activeCard = cards[cardIdx]

    const resourceRow = (r) => (
      <div key={r.id} className="clean-row">
        <div className="flex-1 min-w-[140px]">
          <b className="text-sm block">{r.title}</b>
          <small className="mut">
            {r.kind.replace('_', ' ')}
            {r.module_number ? ` · Ch ${r.module_number}` : ''}
          </small>
        </div>
        <div className="flex gap-1.5 flex-wrap">
          {!detail.is_project_subject && (
            <button type="button" className="btn s" disabled={!!resBusy} onClick={() => runResourceExplain(r)}>
              <Icon name="sparkles" /> {resBusy === `r${r.id}` ? 'Thinking...' : 'Explain with AI'}
            </button>
          )}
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
    )

    const resultPanel = resOut && (
      <div id="res-ai-out" className="card grid gap-3" style={{ borderLeft: '6px solid var(--ac)' }}>
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="min-w-0">
            <b className="text-sm block">AI explanation: {resOut.title}</b>
            <small className="mut">{resOut.source}</small>
          </div>
          <div className="flex gap-2">
            <button type="button" className="btn s g" disabled={!!resBusy} onClick={() => runResourceExplain(resOut.rsc, resOut.topic, true)}>
              {resBusy ? 'Thinking...' : 'Explain Differently'}
            </button>
            <button type="button" className="btn s g" onClick={() => setResOut(null)}>
              Close
            </button>
          </div>
        </div>
        {resOut.sections ? (
          <ExplainCard data={resOut} source={resOut.source} label={resOut.label} targetType={resOut.type} />
        ) : (
          <AIBox text={resOut.text} source={resOut.source} label={resOut.label} targetType={resOut.type} />
        )}
      </div>
    )

    const isQpRes = (r) => r.kind === 'question_paper' || (!['question_bank', 'notes', 'lab'].includes(r.kind) && /\b(m?qp|question\s*papers?|model\s*question)\b/i.test(r.title || ''))
    const qpList = [...(detail.question_papers || []), ...(detail.resources || []).filter(isQpRes)]
    const allRes = (detail.resources || []).filter((r) => !isQpRes(r))
    const noChapters = mods.length === 0

    return (
      <div className="grid gap-5">
        {/* Subject header (always visible) */}
        <div className="card grid gap-3">
          <div className="flex items-center justify-between gap-3 flex-wrap">
            <div className="flex items-center gap-3 flex-wrap">
              {inChapter ? (
                <button type="button" className="btn s g" onClick={() => setInChapter(false)}>
                  ← All Chapters
                </button>
              ) : (
                <button type="button" className="btn s g" onClick={() => setDetail(null)}>
                  ← All Subjects
                </button>
              )}
              <div>
                <h2 className="mb-0 text-2xl">
                  {detail.code} · {detail.name}
                </h2>
                <small className="mut">
                  {detail.credits} credits · {noChapters ? `${detail.subject_type} · learn from the additional resources` : `${doneCount}/${mods.length} chapters done (${pct}%)`}
                  {detail.exam_date ? ` · Next date: ${detail.exam_date}` : ''}
                </small>
              </div>
            </div>
            {detail.weak_topics?.length > 0 && !inChapter && (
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
          {!noChapters && <Bar pct={pct} color="var(--ok)" />}
        </div>

        {/* LEVEL 1: chapter list (number, name, description, arrow) */}
        {!inChapter && (
          <div className="tabs mb-0">
            {!noChapters && (
              <button type="button" className={subTab === 'chapters' ? 'on' : ''} onClick={() => setSubTab('chapters')}>
                Chapters ({mods.length})
              </button>
            )}
            <button type="button" className={subTab === 'resources' ? 'on' : ''} onClick={() => setSubTab('resources')}>
              Additional Resources ({allRes.length})
            </button>
            {detail.question_bank_available && (
              <>
                <button type="button" className={subTab === 'papers' ? 'on' : ''} onClick={() => setSubTab('papers')}>
                  Question Papers ({qpList.length})
                </button>
                <button
                  type="button"
                  className={subTab === 'mockhist' ? 'on' : ''}
                  onClick={() => {
                    setSubTab('mockhist')
                    loadMockHistory()
                  }}
                >
                  Mock Paper History
                </button>
              </>
            )}
            <button type="button" className={subTab === 'starred' ? 'on' : ''} onClick={() => setSubTab('starred')}>
              <Icon name="star" fill /> Starred
            </button>
            <button type="button" className={subTab === 'quizhist' ? 'on' : ''} onClick={() => setSubTab('quizhist')}>
              Quiz History
            </button>
            <button type="button" className={subTab === 'cardhist' ? 'on' : ''} onClick={() => setSubTab('cardhist')}>
              Flashcard History
            </button>
          </div>
        )}

        {!inChapter && subTab === 'chapters' && (
          <div className="grid gap-3">
            {!mods.length && <Empty t="No chapters yet" d="Chapters for this subject have not been published yet." />}
            {mods.map((m, idx) => {
              const c = CHAPTER_TONES[idx % CHAPTER_TONES.length]
              return (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => enterChapter(idx)}
                  className="text-left w-full p-4 rounded-2xl flex items-center gap-4 cursor-pointer transition-transform hover:-translate-y-0.5"
                  style={{ background: c.bg, border: `2px solid ${c.bd}`, boxShadow: `4px 4px 0 ${c.bd}`, color: '#0e1a4f' }}
                >
                  <span
                    className="shrink-0 w-12 h-12 rounded-xl flex items-center justify-center text-xl font-extrabold"
                    style={{ background: c.bd, color: '#fff' }}
                  >
                    {m.module_number}
                  </span>
                  <span className="flex-1 grid gap-1 min-w-0">
                    <span className="flex items-center gap-2 flex-wrap">
                      <b className="text-base">
                        Module {m.module_number}: {m.title}
                      </b>
                      {m.done ? (
                        <span className="text-xs font-bold px-2 py-0.5 rounded-md" style={{ background: '#d3f9e8', border: '1px solid #00a86b' }}>
                          ✓ Done
                        </span>
                      ) : null}
                    </span>
                    <span className="text-sm">{m.description || (m.topics || []).slice(0, 5).join(' · ') || 'Open to see notes, AI help, flashcards and quiz.'}</span>
                  </span>
                  <span className="shrink-0 text-3xl font-bold" style={{ color: c.bd }} aria-hidden>
                    →
                  </span>
                </button>
              )
            })}
          </div>
        )}

        {/* LEVEL 2: inside one chapter */}
        {inChapter && activeMod && (
          <>
            <div className="card grid gap-3">
              <div className="flex items-center justify-between gap-2 flex-wrap">
                <div>
                  <h3 className="mb-0">
                    Module {activeMod.module_number}: {activeMod.title}
                  </h3>
                  {activeMod.description ? <small className="mut">{activeMod.description}</small> : null}
                </div>
                <label className="flex items-center gap-2 text-xs font-bold cursor-pointer px-2.5 py-1.5 rounded-lg border-2 border-[var(--bd)] bg-[var(--bg)]">
                  <input type="checkbox" className="w-4 h-4" checked={activeMod.done} onChange={() => toggleMod(activeMod)} />
                  Mark Ch {activeMod.module_number} Done
                </label>
              </div>
              <div className="tabs mb-0">
                {CHAPTER_TABS.map((t) => {
                  const on = t.tab === 1 ? tab === 1 && (t.mode === 'flashcards') === (aiMode === 'flashcards') : tab === t.tab
                  return (
                    <button
                      key={t.label}
                      type="button"
                      className={on ? 'on' : ''}
                      onClick={() => {
                        setTab(t.tab)
                        if (t.mode) {
                          setAiMode(t.mode === 'flashcards' ? 'flashcards' : aiMode === 'flashcards' ? 'explain' : aiMode)
                          if (t.mode === 'flashcards' && !revision) loadFlashcards(activeMod)
                        }
                      }}
                    >
                      {t.label}
                    </button>
                  )
                })}
              </div>
            </div>
          </>
        )}

        {/* TAB 0: Notes & Videos for Active Chapter ONLY */}
        {inChapter && tab === 0 && activeMod && (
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
                      <Icon name="sparkles" /> Explain {tp}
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

            {allRes.length > 0 && (() => {
              const mine = allRes.filter((r) => r.module_number === activeMod.module_number)
              const rest = allRes.filter((r) => r.module_number !== activeMod.module_number)
              return (
                <>
                  {mine.length > 0 && (
                    <div className="card grid gap-2">
                      <h4 className="mb-0">Additional resources for Chapter {activeMod.module_number}</h4>
                      <div className="grid sm:grid-cols-2 gap-2">{mine.map(resourceRow)}</div>
                    </div>
                  )}
                  {resultPanel}
                  {rest.length > 0 && (
                    <div className="card grid gap-2">
                      <h4 className="mb-0">{mine.length ? 'Other subject resources' : 'Additional Subject Resources'}</h4>
                      <div className="grid sm:grid-cols-2 gap-2">{rest.map(resourceRow)}</div>
                    </div>
                  )}
                </>
              )
            })()}
          </div>
        )}

        {/* TAB 1: AI Tutor & Interactive Flashcards */}
        {inChapter && tab === 1 && activeMod && (
          <div className="card grid gap-4">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h3 className="mb-0">
                  {aiMode === 'flashcards' ? 'Flashcards' : 'Ask AI'} · Chapter {activeMod.module_number}: {activeMod.title}
                </h3>
                <small className="mut">Everything you do here is saved in this chapter's history and can be exported as PDF.</small>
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
                    placeholder={`Ask any doubt about Chapter ${activeMod.module_number}... (e.g. solve x^2-5x+6=0, or draw a DFA for strings ending in 01)`}
                    value={doubtQ}
                    onChange={(e) => setDoubtQ(e.target.value)}
                  />
                  <button className="btn s g" disabled={aiBusy}>
                    Ask Doubt
                  </button>
                </form>

                {aiOut && aiOut.type === 'ai_answer' && aiOut.topic && (
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <small className="mut">Your doubt: {aiOut.topic}</small>
                    <StarButton
                      type="doubt"
                      text={aiOut.topic}
                      title={aiOut.topic}
                      subjectId={detail.id}
                      moduleId={activeMod.id}
                      payload={{
                        question: aiOut.topic,
                        answer: aiOut.answer || aiOut.text,
                        sections: aiOut.sections || null,
                        source: aiOut.source,
                        ai_used: aiOut.ai_used,
                      }}
                    />
                  </div>
                )}

                {aiOut &&
                  (aiOut.sections ? (
                    <ExplainCard data={aiOut} source={aiOut.source} label={aiOut.label} targetType={aiOut.type} />
                  ) : (
                    <AIBox text={aiOut.text} source={aiOut.source} label={aiOut.label} targetType={aiOut.type} />
                  ))}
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

                <AIStatus aiUsed={revision?.ai_used} reason={revision?.fallback_reason} what="These flashcards" />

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
                              {cardFlipped ? '✓ Answer' : `${CARD_TYPE_LABEL[activeCard.card_type] || 'Question'} · Card ${cardIdx + 1}`}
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
                          <div className="text-lg font-bold my-4 leading-snug whitespace-pre-wrap" style={{ color: '#0e1a4f' }}>
                            {cardFlipped ? activeCard.back : activeCard.front}
                          </div>
                          <div className="text-xs font-semibold" style={{ color: cardTheme.accent }}>
                            {cardFlipped
                              ? activeCard.mnemonic
                                ? `Memory trick: ${activeCard.mnemonic}`
                                : activeCard.tip
                                  ? `Tip: ${activeCard.tip}`
                                  : ''
                              : activeCard.hint
                                ? `Hint: ${activeCard.hint} · tap to reveal`
                                : 'Think first, then tap the card to reveal the answer'}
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
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              className="btn s g"
                              onClick={() => setCardFlipped((f) => !f)}
                            >
                              Flip Card
                            </button>
                            <StarButton
                              type="flashcard"
                              text={activeCard.front}
                              title={activeCard.front}
                              subjectId={detail.id}
                              moduleId={activeMod.id}
                              payload={{
                                front: activeCard.front,
                                back: activeCard.back,
                                hint: activeCard.hint,
                                mnemonic: activeCard.mnemonic,
                                tip: activeCard.tip,
                                topic: activeCard.topic,
                                card_type: activeCard.card_type,
                              }}
                            />
                          </div>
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
          </div>
        )}

        {/* TAB 2: 30-Question Dynamic Chapter Quiz */}
        {inChapter && tab === 2 && activeMod && (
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
              <>
              <AIStatus aiUsed={quiz.ai_used} reason={quiz.fallback_reason} what="This quiz" />
              {quiz.ai_used && quiz.ai_question_count < (quiz.questions?.length || 0) && (
                <div className="p-2 rounded-lg border border-amber-400 bg-amber-50 text-amber-900 text-xs mb-2">
                  Only {quiz.ai_question_count} of {quiz.questions.length} questions were written by AI this time; the rest are basic
                  questions made from your notes. Press "new questions" to try again.
                </div>
              )}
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
                renderStar={(d) => (
                  <StarButton
                    type="quiz_question"
                    text={d.prompt}
                    title={d.prompt}
                    subjectId={detail.id}
                    moduleId={activeMod.id}
                    payload={{
                      prompt: d.prompt,
                      topic: d.topic,
                      correct_answer: d.correct_answer,
                      your_answer: d.your_answer,
                      correct: d.correct,
                      feedback: d.feedback,
                    }}
                  />
                )}
                onRefresh={() => startQuiz(activeMod, true, quizCount)}
                onSubmit={submitQuiz}
                onClose={() => {
                  setQuiz(null)
                  setQuizRes(null)
                }}
              />
              </>
            )}
          </div>
        )}

        {/* TAB 3: Question Bank & Mock Paper */}
        {/* Additional resources of the whole subject: the main place to learn labs, projects, internships and NSS/Yoga */}
        {!inChapter && subTab === 'resources' && (
          <div className="grid gap-4">
            {detail.is_project_subject && (
              <>
              <div className="card grid gap-3" style={{ borderLeft: '6px solid var(--ok)' }}>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <span className="clean-chip ok font-semibold">
                      {detail.project_kind === 'mini' ? 'Mini Project' : 'Major Project'} · Semester {detail.semester || ''}
                    </span>
                    <h3 className="mb-0 mt-1">
                      {detail.connected_project ? detail.connected_project.title : `Your ${detail.name} Idea`}
                    </h3>
                    {detail.connected_project && (
                      <small className="mut">
                        {[detail.connected_project.provider, detail.connected_project.level, detail.connected_project.duration].filter(Boolean).join(' · ')}
                        {!detail.connected_project.custom ? ' · Chosen from Projects (cannot be edited)' : ''}
                      </small>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {detail.connected_project?.custom && (
                      <button type="button" className="btn s g" onClick={() => setProjEditOpen((v) => !v)}>
                        {projEditOpen ? 'Close editor' : 'Edit my project'}
                      </button>
                    )}
                    <button type="button" className="btn s g" onClick={() => navigate('/projects')}>
                      {detail.connected_project ? 'Change from Projects' : 'Browse Projects →'}
                    </button>
                    {detail.connected_project && (
                      <button type="button" className="btn s g" onClick={disconnectProject}>
                        Disconnect
                      </button>
                    )}
                  </div>
                </div>

                {(!detail.connected_project || (detail.connected_project.custom && projEditOpen)) && (
                  <form className="grid gap-2.5 p-3 rounded-xl border border-[var(--bd)] bg-[var(--bg)]" onSubmit={saveCustomProject}>
                    <b className="text-sm">{detail.connected_project ? 'Edit your project' : 'Add your own project (or pick one from Projects)'}</b>
                    <label className="grid gap-1 text-xs font-semibold">
                      Title *
                      <input
                        type="text"
                        required
                        placeholder="e.g. Smart Campus Attendance & Energy Monitor"
                        value={projForm.title}
                        onChange={(e) => setProjForm({ ...projForm, title: e.target.value })}
                      />
                    </label>
                    <label className="grid gap-1 text-xs font-semibold">
                      Problem statement *
                      <textarea
                        rows={2}
                        required
                        placeholder="What exact problem are you solving, who faces it, and why does it matter?"
                        value={projForm.problem_statement}
                        onChange={(e) => setProjForm({ ...projForm, problem_statement: e.target.value })}
                      />
                    </label>
                    <label className="grid gap-1 text-xs font-semibold">
                      Description *
                      <textarea
                        rows={3}
                        required
                        placeholder="Describe key features, modules, users, and expected outcome..."
                        value={projForm.description}
                        onChange={(e) => setProjForm({ ...projForm, description: e.target.value })}
                      />
                    </label>
                    <label className="grid gap-1 text-xs font-semibold">
                      Tech stack / Skills (comma-separated, optional)
                      <input
                        type="text"
                        placeholder="e.g. Python, FastAPI, React, SQL"
                        value={projForm.skills}
                        onChange={(e) => setProjForm({ ...projForm, skills: e.target.value })}
                      />
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <button type="submit" className="btn s" disabled={projSaving}>
                        {projSaving ? 'Saving...' : 'Save project'}
                      </button>
                      {detail.connected_project && (
                        <button type="button" className="btn s g" onClick={() => setProjEditOpen(false)}>
                          Cancel
                        </button>
                      )}
                    </div>
                  </form>
                )}

                {detail.connected_project && !projEditOpen && (
                  <>
                    {detail.connected_project.problem_statement && (
                      <div className="p-2.5 rounded-xl border border-[var(--bd)] bg-[var(--bg)] text-sm">
                        <small className="font-bold uppercase tracking-wide mut block">Problem Statement</small>
                        <p className="mb-0 mt-1">{detail.connected_project.problem_statement}</p>
                      </div>
                    )}
                    {detail.connected_project.description && (
                      <div className="text-sm">
                        <small className="font-bold uppercase tracking-wide mut block">Description</small>
                        <p className="mb-0 mt-0.5">{detail.connected_project.description}</p>
                      </div>
                    )}
                    {detail.connected_project.skills?.length > 0 && (
                      <div className="flex flex-wrap gap-1.5 items-center">
                        <span className="text-xs font-bold mut">Tech stack / Skills:</span>
                        {detail.connected_project.skills.map((sk) => (
                          <span key={sk} className="clean-chip">{sk}</span>
                        ))}
                      </div>
                    )}
                    {detail.connected_project.milestones?.length > 0 && (
                      <div className="grid gap-1 p-2.5 rounded-xl border border-[var(--ln)] bg-[var(--pa)] text-xs">
                        <b className="uppercase tracking-wide mut">Project stages / milestones</b>
                        {detail.connected_project.milestones.map((ms, idx) => (
                          <div key={idx}>
                            {idx + 1}. {ms}
                          </div>
                        ))}
                      </div>
                    )}
                    <div className="flex flex-wrap gap-2">
                      {/^https?:/.test(detail.connected_project.url || '') && (
                        <a className="btn s" href={detail.connected_project.url} target="_blank" rel="noopener noreferrer">
                          Open project guide ↗
                        </a>
                      )}
                      <button type="button" className="btn s g" onClick={() => navigate('/day')}>
                        Open Daily Plan →
                      </button>
                    </div>
                  </>
                )}
              </div>

              {/* The one AI Project Guide for this project: ideas and content guidance only */}
              {detail.connected_project ? (
                <div className="card grid gap-3" style={{ borderLeft: '6px solid var(--ac)' }}>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <h3 className="mb-0">AI Project Guide</h3>
                      <small className="mut">
                        Ask for ideas and guidance on your project content. It gives short ideas, not code or flowcharts.
                      </small>
                    </div>
                    {projChat.length > 0 && (
                      <button type="button" className="btn s g" onClick={clearProjectChat}>
                        Clear chat
                      </button>
                    )}
                  </div>

                  <div className="flex flex-wrap gap-1.5">
                    {[
                      'Ideas to improve my problem statement',
                      'What features should I include?',
                      'What should I write in each report section?',
                      'What may they ask in viva?',
                    ].map((promptTxt) => (
                      <button
                        key={promptTxt}
                        type="button"
                        className="branch-pill"
                        disabled={projChatBusy}
                        onClick={() => sendProjectChat(promptTxt)}
                      >
                        <Icon name="sparkles" /> {promptTxt}
                      </button>
                    ))}
                  </div>

                  {projChat.length > 0 ? (
                    <div className="grid gap-2.5 max-h-[380px] overflow-auto p-2 rounded-xl border border-[var(--ln)] bg-[var(--bg)]">
                      {projChat.map((m) => (
                        <div key={m.id} className="grid gap-1.5">
                          <div className="justify-self-end max-w-[88%] px-3 py-2 rounded-xl border border-[var(--bd)] bg-[var(--pa)] text-sm font-semibold">
                            {m.question}
                          </div>
                          <div className="justify-self-start max-w-[94%] px-3 py-2.5 rounded-xl border border-[var(--ln)] bg-[var(--bg)] text-sm grid gap-1">
                            <CleanText text={m.answer} className="whitespace-pre-wrap" />
                            <small className="mut">{m.label || 'AI-generated, please verify'}</small>
                          </div>
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="p-3 rounded-xl border border-dashed border-[var(--ln)] text-xs mut">
                      No messages yet. Tap a suggestion above or type your own question.
                    </div>
                  )}

                  <form
                    className="flex flex-wrap gap-2"
                    onSubmit={(e) => {
                      e.preventDefault()
                      sendProjectChat()
                    }}
                  >
                    <input
                      type="text"
                      className="flex-1 min-w-[200px]"
                      placeholder="Ask about your project (e.g. Which dataset should I use?)"
                      value={projMsg}
                      onChange={(e) => setProjMsg(e.target.value)}
                    />
                    <button type="submit" className="btn s" disabled={projChatBusy || projMsg.trim().length < 2}>
                      {projChatBusy ? 'Thinking...' : 'Ask AI'}
                    </button>
                  </form>
                </div>
              ) : (
                <div className="p-3 rounded-xl border border-dashed border-[var(--ln)] text-xs mut">
                  Choose a project from Projects or add your own above. The AI Project Guide appears once a project is saved.
                </div>
              )}
              </>
            )}

            {!detail.is_project_subject && (
            <div className="card grid gap-3">
              <div>
                <h3 className="mb-0">Ask AI about {detail.name}</h3>
                <small className="mut">
                  {noChapters
                    ? 'This subject has no chapters. The AI explains it from its additional resources, or from any topic you type.'
                    : 'Explain anything in this subject, or tap Explain with AI on a resource below.'}
                </small>
              </div>
              <form
                className="flex flex-wrap gap-2"
                onSubmit={(e) => {
                  e.preventDefault()
                  runResourceExplain(null, subjectTopic)
                }}
              >
                <input
                  type="text"
                  className="flex-1 min-w-[200px]"
                  placeholder={
                    detail.subject_type === 'Lab'
                      ? 'A program, experiment or concept from this lab (leave empty to explain the whole lab)'
                      : 'A topic to explain (leave empty to explain the whole subject)'
                  }
                  value={subjectTopic}
                  onChange={(e) => setSubjectTopic(e.target.value)}
                />
                <button className="btn s" disabled={!!resBusy}>
                  <Icon name="sparkles" /> {resBusy === 'subject' ? 'Thinking...' : 'Explain with AI'}
                </button>
              </form>
            </div>
            )}

            {!detail.is_project_subject && resultPanel}

            {allRes.length ? (
              <div className="card grid gap-2">
                <h4 className="mb-0">Additional Resources</h4>
                <div className="grid gap-2">{allRes.map(resourceRow)}</div>
              </div>
            ) : (
              <Empty t="No additional resources yet" d={detail.is_project_subject ? 'Nothing has been added for this subject yet.' : 'Nothing has been added for this subject yet. You can still ask the AI above.'} />
            )}
          </div>
        )}

        {/* Question papers of the subject (separate group) + mock paper generator */}
        {!inChapter && subTab === 'papers' && detail.question_bank_available && (
          <div className="grid gap-5">
            <div className="card grid gap-2">
              <h3 className="mb-0">Question Papers · {detail.code}</h3>
              {scanInfo?.questions > 0 && (
                <small className="mut">
                  Scanned {scanInfo.questions} questions from {scanInfo.papers} paper(s).
                </small>
              )}
              {qpList.length ? (
                qpList.map((p) => (
                  <div key={`${p.kind || 'qp'}-${p.id}`} className="clean-row">
                    <div className="flex-1 min-w-[140px]">
                      <b className="text-sm block">{p.title}</b>
                      <small className="mut">
                        {p.exam_month ? `${p.exam_month} ${p.exam_year}` : 'Question paper'}
                      </small>
                    </div>
                    <div className="flex gap-1.5 flex-wrap">
                      {p.preview_url && (
                        <button type="button" className="btn s g" onClick={() => setFullscreenUrl(p.preview_url)}>
                          View
                        </button>
                      )}
                      {p.download_url && (
                        <a className="btn s g" href={p.download_url} target="_blank" rel="noreferrer">
                          Download
                        </a>
                      )}
                    </div>
                  </div>
                ))
              ) : null}
            </div>

            <div className="card grid gap-3">
              <div className="flex items-center justify-between gap-3 flex-wrap">
                <div>
                  <h3 className="mb-0">Mock Paper</h3>
                  <small className="mut">
                    Studies all {qpList.length} question paper(s) of {detail.code}, finds the most repeated topics and writes a fresh paper. A question is never repeated. 
                  </small>
                </div>
                <div className="flex gap-2">
                  {practicePaper?.sections?.length > 0 && (
                    <button type="button" className="btn s g" onClick={() => downloadPaperPdf(practicePaper)}>
                      Save as PDF
                    </button>
                  )}
                  <button type="button" className="btn s" disabled={paperBusy} onClick={() => loadPractice(true, 'ai')}>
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
                    {practicePaper.history_id && <span className="mut">Saved to Mock Paper History.</span>}
                  </div>

                  {practicePaper.sections.map((sec) => (
                    <div key={sec.module_number} className="grid gap-2">
                      <b className="text-sm uppercase tracking-wide">
                        Module {sec.module_number}
                        {sec.title ? ` · ${sec.title}` : ''}
                        {sec.ai_generated && <span className="clean-chip ml-2">AI-written</span>}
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
          </div>
        )}

        {!inChapter && subTab === 'mockhist' && detail.question_bank_available && (
          <div className="card grid gap-2">
            <h3 className="mb-0">Mock Paper History</h3>
            {histBusy && <small className="mut">Loading...</small>}
            {mockHist && !mockHist.length && <p className="mut text-sm mb-0">No mock paper yet. Generate one from the Question Papers tab.</p>}
            {(mockHist || []).map((h) => (
              <div key={h.id} className="clean-row">
                <div className="flex-1 min-w-[140px]">
                  <b className="text-sm block">{h.title}</b>
                  <small className="mut">
                    {h.total_marks} marks · {h.modules} modules · {h.source.replace('_', ' ')}
                  </small>
                </div>
                <div className="flex gap-1.5 flex-wrap">
                  <button type="button" className="btn s g" onClick={() => openSavedPaper(h.id)}>
                    Open
                  </button>
                  <button
                    type="button"
                    className="btn s g"
                    onClick={async () => {
                      try {
                        downloadPaperPdf(await api(`/api/student/academic/ai/mock-papers/item/${h.id}`))
                      } catch (ex) {
                        toast(ex.message)
                      }
                    }}
                  >
                    Save as PDF
                  </button>
                  <button type="button" className="btn s g" onClick={() => deleteSavedPaper(h.id)}>
                    Delete
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}

        {/* Starred doubts, quiz questions and flashcards */}
        {!inChapter && subTab === 'starred' && <StarredPanel subject={detail} />}
        {!inChapter && subTab === 'quizhist' && <ChapterHistory subject={detail} only="quiz" />}
        {!inChapter && subTab === 'cardhist' && <ChapterHistory subject={detail} only="flashcards" />}
        {inChapter && tab === 5 && activeMod && <StarredPanel subject={detail} module={activeMod} />}

        {/* Chapter history (this chapter only) + PDF export */}
        {inChapter && tab === 4 && activeMod && <ChapterHistory subject={detail} module={activeMod} />}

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
                {s.modules_total ? (
                  <>
                    <div className="flex justify-between text-xs mut">
                      <span>Chapters completed</span>
                      <span>
                        {s.modules_done}/{s.modules_total} ({pct}%)
                      </span>
                    </div>
                    <Bar pct={pct} color="var(--ok)" />
                  </>
                ) : (
                  <div className="grid gap-1">
                    {s.is_project_subject && s.connected_project ? (
                      <div className="p-2 rounded-lg border border-[var(--ok)] bg-[var(--pa)] text-xs">
                        <b className="block truncate">Selected project: {s.connected_project.title}</b>
                        {s.connected_project.skills?.length > 0 && (
                          <span className="mut block truncate">{s.connected_project.skills.slice(0, 4).join(' · ')}</span>
                        )}
                      </div>
                    ) : (
                      <div className="text-xs mut">
                        {s.is_project_subject ? 'Pick a project from Projects and continue to this subject.' : 'No chapters: learn it from the additional resources and the AI.'}
                      </div>
                    )}
                  </div>
                )}
              </div>

              <div className="flex gap-2">
                <button type="button" className="btn s" onClick={() => openSubject(s.id)}>
                  Open Study Workspace →
                </button>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
