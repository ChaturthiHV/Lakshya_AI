import { useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { exportElementToPdf, waitForDiagrams } from '../exportPdf'
import { CleanText, ExplainCard, Icon, NODE_PALETTE } from '../ui'
import { StarButton } from './StarButton'

const FILTERS = [
  ['ALL', 'Everything'],
  ['explain', 'Explanations'],
  ['doubt_chat', 'Doubts'],
  ['flashcards', 'Flashcards'],
  ['translate', 'Translations'],
  ['quiz', 'Quizzes'],
]

const FEATURE_LABEL = {
  explain: 'Explanation',
  doubt_chat: 'Doubt',
  flashcards: 'Flashcards',
  translate: 'Translation',
  quiz: 'Quiz',
}

const FEATURE_TONE = {
  explain: NODE_PALETTE[0],
  doubt_chat: NODE_PALETTE[4],
  flashcards: NODE_PALETTE[2],
  translate: NODE_PALETTE[5],
  quiz: NODE_PALETTE[1],
}

function QuizReview({ detail, subjectId, moduleId }) {
  if (!detail) return <small className="mut">Loading answers...</small>
  return (
    <div className="grid gap-2">
      {(detail.details || []).map((d, i) => (
        <div
          key={i}
          className="p-2.5 rounded-lg text-xs grid gap-1 pdf-avoid"
          style={{
            background: d.correct ? '#e6fbf1' : '#ffeaf0',
            borderLeft: `5px solid ${d.correct ? '#00a86b' : '#f0436a'}`,
            color: '#0e1a4f',
          }}
        >
          <b>
            Q{i + 1}: {d.correct ? '✓ Correct' : '✗ Incorrect'}
            {d.tier ? ` · ${d.tier}` : ''}
          </b>
          {d.prompt ? <div className="font-semibold text-sm">{d.prompt}</div> : null}
          <div>
            <b>Your answer:</b> {d.your_answer || 'Skipped'}
          </div>
          {d.feedback ? <div>{d.feedback}</div> : null}
          {d.prompt ? (
            <div className="no-pdf">
              <StarButton
                type="quiz_question"
                text={d.prompt}
                title={d.prompt}
                subjectId={subjectId}
                moduleId={moduleId}
                payload={{
                  prompt: d.prompt,
                  topic: d.topic,
                  correct_answer: d.correct_answer,
                  your_answer: d.your_answer,
                  correct: d.correct,
                  feedback: d.feedback,
                }}
              />
            </div>
          ) : null}
        </div>
      ))}
    </div>
  )
}

function FlashDeck({ cards, subjectId, moduleId }) {
  return (
    <div className="grid sm:grid-cols-2 gap-2">
      {cards.map((c, i) => {
        const t = NODE_PALETTE[i % NODE_PALETTE.length]
        return (
          <div
            key={i}
            className="p-3 rounded-xl text-xs pdf-avoid"
            style={{ background: t.fill, border: `2px solid ${t.stroke}`, color: '#0e1a4f' }}
          >
            <b className="text-sm block">
              {i + 1}. {c.front}
            </b>
            <div className="mt-1 whitespace-pre-wrap">{c.back}</div>
            {c.mnemonic ? <div className="mt-1 font-semibold">Memory trick: {c.mnemonic}</div> : null}
            <div className="mt-2 no-pdf">
              <StarButton
                type="flashcard"
                text={c.front}
                title={c.front}
                subjectId={subjectId}
                moduleId={moduleId}
                payload={{ front: c.front, back: c.back, hint: c.hint, mnemonic: c.mnemonic, tip: c.tip, topic: c.topic, card_type: c.card_type }}
              />
            </div>
          </div>
        )
      })}
    </div>
  )
}

// One history row. `open` shows the full colourful answer; the PDF always renders everything open.
function Entry({ item, open, onToggle, detail, onNeedDetail, onDelete, forPdf, subjectId, moduleId }) {
  const tone = FEATURE_TONE[item.kind] || NODE_PALETTE[0]
  const showFull = open || forPdf
  const j = item.response_json
  const isExplain = (item.feature === 'explain' || item.feature === 'doubt_chat') && j && !Array.isArray(j) && (j.simple_explanation || j.direct_answer)
  const cards = item.feature === 'flashcards' && Array.isArray(j) ? j : null

  useEffect(() => {
    if (showFull && item.kind === 'quiz' && !detail) onNeedDetail?.(item.id)
  }, [showFull])

  return (
    <div
      className="grid gap-2 p-3 rounded-xl pdf-avoid"
      style={{ background: '#ffffff', border: `2px solid ${tone.stroke}`, borderLeftWidth: 8, color: '#0e1a4f' }}
    >
      <div className="flex items-start justify-between gap-2 flex-wrap">
        <div>
          <b className="text-sm">{item.title}</b>
          <div className="text-xs" style={{ color: '#4d5a8f' }}>
            {new Date(item.when).toLocaleString()}
            {item.source ? ` · ${item.source}` : ''}
          </div>
        </div>
        <div className="flex items-center gap-2 flex-wrap">
          <span className="text-xs font-bold px-2 py-0.5 rounded-md" style={{ background: tone.fill, border: `1px solid ${tone.stroke}`, lineHeight: 1.6 }}>
            {FEATURE_LABEL[item.kind] || item.kind}
          </span>
          {item.kind === 'quiz' && (
            <span
              className="text-xs font-bold px-2 py-0.5 rounded-md"
              style={{
                background: item.accuracy_pct >= 70 ? '#d3f9e8' : item.accuracy_pct >= 45 ? '#fff3bf' : '#ffe0e9',
                border: '1px solid #0e1a4f',
              }}
            >
              {item.score}/{item.total} ({item.accuracy_pct}%)
            </span>
          )}
          {!forPdf && (
            <button type="button" className="btn s g no-pdf" onClick={onToggle}>
              {open ? 'Collapse' : item.kind === 'quiz' ? 'Review answers' : 'View full'}
            </button>
          )}
          {!forPdf && item.kind === 'doubt_chat' && (
            <StarButton
              type="doubt"
              text={item.prompt_text || item.title}
              title={item.prompt_text || item.title}
              subjectId={subjectId}
              moduleId={moduleId}
              payload={{
                question: item.prompt_text || item.title,
                answer: item.response_text,
                sections: item.response_json && !Array.isArray(item.response_json) ? item.response_json : null,
                source: item.source,
                ai_used: item.ai_used,
              }}
            />
          )}
          {!forPdf && onDelete && (
            <button type="button" className="btn s g no-pdf" aria-label="Delete this entry" title="Delete this entry" onClick={() => onDelete(item)}>
              <Icon name="trash" /> Delete
            </button>
          )}
        </div>
      </div>

      {item.prompt_text && item.kind !== 'quiz' ? (
        <div className="text-xs" style={{ color: '#4d5a8f' }}>
          <b>Asked:</b> {item.prompt_text}
        </div>
      ) : null}

      {item.kind === 'quiz' ? (
        <>
          {item.weak_topics?.length ? <div className="text-xs">Weak topics: {item.weak_topics.join(', ')}</div> : null}
          {showFull ? <QuizReview detail={detail} subjectId={subjectId} moduleId={moduleId} /> : null}
        </>
      ) : showFull ? (
        isExplain ? (
          <ExplainCard data={{ sections: j, ai_used: item.ai_used, topic: item.title }} source={item.source} />
        ) : cards ? (
          <FlashDeck cards={cards} subjectId={subjectId} moduleId={moduleId} />
        ) : (
          <CleanText text={item.response_text} className="text-sm leading-relaxed whitespace-pre-wrap" />
        )
      ) : (
        <CleanText
          text={`${(item.response_text || '').slice(0, 220)}${(item.response_text || '').length > 220 ? '...' : ''}`}
          className="text-sm leading-relaxed whitespace-pre-wrap"
        />
      )}
    </div>
  )
}

// `module` set -> one chapter's history. `module` omitted -> whole subject.
// `only` ('quiz' | 'flashcards') narrows it to just quiz history or flashcard history.
export function ChapterHistory({ subject, module, only }) {
  const { toast } = useApp()
  const [data, setData] = useState(null)
  const [filter, setFilter] = useState('ALL')
  const scopeLabel = only === 'quiz' ? 'Quiz' : only === 'flashcards' ? 'Flashcard' : ''
  const [openId, setOpenId] = useState(null)
  const [details, setDetails] = useState({})
  const [pdfMode, setPdfMode] = useState(false)
  const [busy, setBusy] = useState(false)
  const pdfRef = useRef(null)

  const load = async () => {
    try {
      const qs = new URLSearchParams({ subject_id: subject.id, limit: '200' })
      if (module) qs.set('module_id', module.id)
      if (only === 'flashcards') qs.set('feature', 'flashcards')
      const res = await api(`/api/student/history?${qs.toString()}`)
      if (only === 'flashcards') res.quiz_history = []
      if (only === 'quiz') res.ai_history = []
      setData(res)
    } catch (ex) {
      toast(ex.message)
      setData({ ai_history: [], quiz_history: [] })
    }
  }

  useEffect(() => {
    setData(null)
    setOpenId(null)
    load()
  }, [subject.id, module?.id, only])

  const items = useMemo(() => {
    if (!data) return []
    const ai = (data.ai_history || []).map((r) => ({ ...r, kind: r.feature, key: `a${r.id}`, when: r.created_at }))
    const qz = (data.quiz_history || []).map((q) => ({
      ...q,
      kind: 'quiz',
      feature: 'quiz',
      key: `q${q.id}`,
      when: q.completed_at,
      response_text: `Score ${q.score}/${q.total} (${q.accuracy_pct}%)`,
    }))
    return [...ai, ...qz].sort((a, b) => new Date(b.when) - new Date(a.when))
  }, [data])

  const shown = items.filter((it) => filter === 'ALL' || it.kind === filter)
  const counts = useMemo(() => {
    const c = { ALL: items.length }
    items.forEach((it) => {
      c[it.kind] = (c[it.kind] || 0) + 1
    })
    return c
  }, [items])

  const needDetail = async (id) => {
    if (details[id]) return
    try {
      const d = await api(`/api/student/history/quiz/${id}`)
      setDetails((p) => ({ ...p, [id]: d }))
    } catch {
      /* ignore */
    }
  }

  const remove = async (item) => {
    if (!window.confirm('Delete this entry from your history? Starred items are kept.')) return
    if (item.kind === 'quiz') await api(`/api/student/history/quiz/${item.id}`, { method: 'DELETE' })
    else await api(`/api/student/history/ai/${item.id}`, { method: 'DELETE' })
    toast('Deleted from chapter history')
    load()
  }

  // "Clear all" respects the active filter: Doubts -> only doubts, Everything -> the whole chapter.
  const clearAll = async () => {
    if (!shown.length) return
    const what = filter === 'ALL' ? 'everything' : (FILTERS.find(([k]) => k === filter) || [])[1]?.toLowerCase()
    if (!window.confirm(`Delete all ${shown.length} ${what} entries in this chapter's history? Starred items are kept. This cannot be undone.`)) return
    try {
      const qs = new URLSearchParams({ subject_id: subject.id })
      if (module) qs.set('module_id', module.id)
      const feat = only === 'flashcards' ? 'flashcards' : only === 'quiz' ? 'quiz' : filter !== 'ALL' ? filter : ''
      if (feat) qs.set('feature', feat)
      const res = await api(`/api/student/history?${qs.toString()}`, { method: 'DELETE' })
      toast(`Cleared ${res.deleted} ${res.deleted === 1 ? 'entry' : 'entries'}`)
      setOpenId(null)
      load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const startExport = async () => {
    if (!shown.length) return
    setBusy(true)
    const missing = shown.filter((it) => it.kind === 'quiz' && !details[it.id])
    const fetched = {}
    await Promise.all(
      missing.map(async (q) => {
        try {
          fetched[q.id] = await api(`/api/student/history/quiz/${q.id}`)
        } catch {
          /* skip */
        }
      })
    )
    setDetails((p) => ({ ...p, ...fetched }))
    setPdfMode(true)
  }

  useEffect(() => {
    if (!pdfMode) return undefined
    let alive = true
    ;(async () => {
      try {
        await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
        await waitForDiagrams(pdfRef.current)
        await exportElementToPdf(pdfRef.current, {
          title: module ? `Chapter ${module.module_number}: ${module.title} · ${scopeLabel || ''} History` : `${subject.name} · ${scopeLabel || 'All'} History`,
          subtitle: `${subject.code} · ${subject.name}`,
          filename: module ? `${subject.code} Chapter ${module.module_number} ${scopeLabel} history` : `${subject.code} ${scopeLabel || 'All'} history`,
        })
      } catch (ex) {
        toast(`Could not create the PDF: ${ex.message || ex}`)
      } finally {
        if (alive) {
          setPdfMode(false)
          setBusy(false)
        }
      }
    })()
    return () => {
      alive = false
    }
  }, [pdfMode])

  if (!data) return <div className="card">Loading history...</div>

  return (
    <div className="card grid gap-4">
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div>
          <h3 className="mb-0">
            {module ? `Chapter ${module.module_number} ${scopeLabel} History · ${module.title}` : `${scopeLabel} History · ${subject.name}`}
          </h3>
          <small className="mut">
            {only === 'quiz'
              ? 'Every quiz you finished for this subject, with scores and full answer review.'
              : only === 'flashcards'
                ? 'Every flashcard deck you generated for this subject.'
                : 'Everything you asked the AI, flashcard decks, translations and quiz scores for this chapter only.'}
          </small>
        </div>
        <div className="flex gap-2 flex-wrap">
          <button type="button" className="btn s g" disabled={busy || !shown.length} onClick={clearAll}>
             <Icon name="trash" /> {filter === 'ALL' ? 'Clear all history' : `Clear all ${(FILTERS.find(([k]) => k === filter) || [])[1] || ''}`}
          </button>
          <button type="button" className="btn s" disabled={busy || !shown.length} onClick={startExport}>
            {busy ? 'Preparing PDF...' : <><Icon name="download" /> Export chapter history (PDF)</>}
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-2" style={only ? { display: 'none' } : undefined}>
        {FILTERS.map(([k, lbl]) => (
          <button key={k} type="button" className={`branch-pill ${filter === k ? 'on' : ''}`} onClick={() => setFilter(k)}>
            {lbl} ({counts[k] || 0})
          </button>
        ))}
      </div>

      {!shown.length ? (
        <p className="text-sm mut mb-0">
          {only === 'quiz'
            ? 'No quizzes finished yet. Take a chapter quiz and your scores will appear here.'
            : only === 'flashcards'
              ? 'No flashcard decks yet. Generate flashcards in any chapter and they will appear here.'
              : 'Nothing saved for this chapter yet. Ask the AI, make flashcards or take the quiz and it will appear here.'}
        </p>
      ) : (
        <div className="grid gap-3">
          {shown.map((it) => (
            <Entry
              key={it.key}
              item={it}
              open={openId === it.key}
              onToggle={() => setOpenId(openId === it.key ? null : it.key)}
              detail={details[it.id]}
              onNeedDetail={needDetail}
              onDelete={remove}
              subjectId={subject.id}
              moduleId={module?.id}
            />
          ))}
        </div>
      )}

      {pdfMode && (
        <div aria-hidden style={{ position: 'fixed', left: -12000, top: 0, width: 724, pointerEvents: 'none' }}>
          <div ref={pdfRef} className="grid gap-3">
            {shown.map((it) => (
              <Entry key={it.key} item={it} open forPdf detail={details[it.id]} subjectId={subject.id} moduleId={module?.id} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
