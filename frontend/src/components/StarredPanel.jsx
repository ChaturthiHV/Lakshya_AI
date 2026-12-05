import { useEffect, useMemo, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { forgetStar, useStarKeys } from '../stars'
import { CleanText, ExplainCard, Icon, NODE_PALETTE } from '../ui'

const FILTERS = [
  ['ALL', 'All starred'],
  ['doubt', 'Doubts'],
  ['quiz_question', 'Quiz questions'],
  ['flashcard', 'Flashcards'],
]
const LABEL = { doubt: 'Doubt', quiz_question: 'Quiz question', flashcard: 'Flashcard' }
const TONE = { doubt: NODE_PALETTE[4], quiz_question: NODE_PALETTE[1], flashcard: NODE_PALETTE[2] }

function Card({ item, onUnstar, showWhere }) {
  const [open, setOpen] = useState(false)
  const p = item.payload || {}
  const tone = TONE[item.item_type] || NODE_PALETTE[0]
  const where = [item.subject_label, item.module_label].filter(Boolean).join(' · ')

  return (
    <div
      className="grid gap-2 p-3 rounded-xl"
      style={{ background: '#ffffff', border: `2px solid ${tone.stroke}`, borderLeftWidth: 8, color: '#0e1a4f' }}
    >
      <div className="flex items-start justify-between gap-2 flex-wrap">
        <div className="grid gap-0.5">
          <span
            className="text-xs font-bold px-2 py-0.5 rounded-md w-fit"
            style={{ background: tone.fill, border: `1px solid ${tone.stroke}` }}
          >
            {LABEL[item.item_type] || item.item_type}
          </span>
          {showWhere && where ? (
            <span className="text-xs" style={{ color: '#4d5a8f' }}>
              {where}
            </span>
          ) : null}
          {item.payload?.skill_name ? (
            <span className="text-xs" style={{ color: '#4d5a8f' }}>
              Skill: {item.payload.skill_name}
            </span>
          ) : null}
        </div>
        <button type="button" className="btn s no-pdf" style={{ background: '#ffd43b', color: '#0e1a4f' }} onClick={() => onUnstar(item)}>
          <Icon name="star" fill /> Unstar
        </button>
      </div>

      {item.item_type === 'doubt' && (
        <>
          <b className="text-sm">{p.question || item.title}</b>
          {open ? (
            p.sections && (p.sections.simple_explanation || p.sections.direct_answer) ? (
              <ExplainCard data={{ sections: p.sections, ai_used: p.ai_used, topic: p.question }} source={p.source} />
            ) : (
              <CleanText text={p.answer || ''} className="text-sm leading-relaxed whitespace-pre-wrap" />
            )
          ) : (
            <CleanText
              text={`${(p.answer || '').slice(0, 200)}${(p.answer || '').length > 200 ? '...' : ''}`}
              className="text-sm leading-relaxed whitespace-pre-wrap"
            />
          )}
          <div>
            <button type="button" className="btn s g" onClick={() => setOpen((o) => !o)}>
              {open ? 'Collapse' : 'View full answer'}
            </button>
          </div>
        </>
      )}

      {item.item_type === 'quiz_question' && (
        <>
          <b className="text-sm">{p.prompt || item.title}</b>
          {p.topic ? <span className="text-xs" style={{ color: '#4d5a8f' }}>Topic: {p.topic}</span> : null}
          {(p.options || []).length ? (
            <ul className="grid gap-1 text-xs">
              {p.options.map((o) => (
                <li key={o}>• {o}</li>
              ))}
            </ul>
          ) : null}
          {open ? (
            <div className="grid gap-1 text-xs p-2 rounded-lg" style={{ background: '#e6fbf1', borderLeft: '5px solid #00a86b' }}>
              <div>
                <b>Correct answer:</b> {p.correct_answer || '—'}
              </div>
              {p.your_answer !== undefined && p.your_answer !== null ? (
                <div>
                  <b>Your answer:</b> {p.your_answer || 'Skipped'} {p.correct === false ? '✗' : p.correct ? '✓' : ''}
                </div>
              ) : null}
              {p.feedback ? <div>{p.feedback}</div> : null}
            </div>
          ) : null}
          <div>
            <button type="button" className="btn s g" onClick={() => setOpen((o) => !o)}>
              {open ? 'Hide answer' : 'Show answer'}
            </button>
          </div>
        </>
      )}

      {item.item_type === 'flashcard' && (
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="text-left p-4 rounded-xl border-2 cursor-pointer grid gap-2"
          style={{ borderColor: '#0e1a4f', background: open ? tone.fill : '#fff', color: '#0e1a4f', boxShadow: '4px 4px 0 #0e1a4f' }}
        >
          <span className="text-xs font-bold">{open ? '✓ Answer' : 'Question · tap to reveal'}</span>
          <span className="text-base font-bold whitespace-pre-wrap">{open ? p.back : p.front}</span>
          {open && (p.mnemonic || p.tip) ? (
            <span className="text-xs font-semibold">{p.mnemonic ? `Memory trick: ${p.mnemonic}` : `Tip: ${p.tip}`}</span>
          ) : null}
          {!open && p.hint ? <span className="text-xs">Hint: {p.hint}</span> : null}
        </button>
      )}
    </div>
  )
}

/** Starred doubts, quiz questions and flashcards. Pass `module` to see one chapter only, otherwise the whole subject. */
export function StarredPanel({ subject, module, only, heading }) {
  const { toast } = useApp()
  const keys = useStarKeys()
  const [items, setItems] = useState(null)
  const [filter, setFilter] = useState('ALL')

  const load = async () => {
    try {
      const qs = new URLSearchParams()
      if (subject?.id) qs.set('subject_id', subject.id)
      if (module?.id) qs.set('module_id', module.id)
      const res = await api(`/api/student/history/starred?${qs.toString()}`)
      // `only` narrows the panel to one kind of item (e.g. quiz questions on the Skills page)
      setItems((res.items || []).filter((i) => !only || i.item_type === only))
    } catch (ex) {
      toast(ex.message)
      setItems([])
    }
  }

  // Reload when the scope changes or when a star elsewhere on the page changes.
  const keyCount = Object.keys(keys).length
  useEffect(() => {
    load()
  }, [subject?.id, module?.id, only, keyCount])

  const counts = useMemo(() => {
    const c = { ALL: (items || []).length }
    ;(items || []).forEach((i) => {
      c[i.item_type] = (c[i.item_type] || 0) + 1
    })
    return c
  }, [items])

  const unstar = async (item) => {
    try {
      await api(`/api/student/history/starred/${item.id}`, { method: 'DELETE' })
      forgetStar(item.ref_key)
      setItems((prev) => (prev || []).filter((i) => i.id !== item.id))
      toast('Removed from Starred')
    } catch (ex) {
      toast(ex.message)
    }
  }

  if (!items) return <div className="card">Loading starred...</div>
  const shown = items.filter((i) => filter === 'ALL' || i.item_type === filter)

  return (
    <div className="card grid gap-4">
      <div>
        <h3 className="mb-0"><Icon name="star" fill style={{ color: '#f5b400' }} /> Starred {heading || (module ? `· Chapter ${module.module_number}` : `· ${subject?.code || 'Subject'}`)}</h3>
        <small className="mut">
          Doubts, quiz questions and flashcards you starred to revise later. Clearing your history never removes starred items.
        </small>
      </div>

      <div className="flex flex-wrap gap-2">
        {FILTERS.filter(([k]) => !only || k === 'ALL' || k === only).map(([k, lbl]) => (
          <button key={k} type="button" className={`branch-pill ${filter === k ? 'on' : ''}`} onClick={() => setFilter(k)}>
            {lbl} ({counts[k] || 0})
          </button>
        ))}
      </div>

      {!shown.length ? (
        <p className="text-sm mut mb-0">
          Nothing starred yet. Tap the star on a doubt answer, a flashcard or a quiz question review to save it here.
        </p>
      ) : (
        <div className="grid gap-3">
          {shown.map((it) => (
            <Card key={it.id} item={it} onUnstar={unstar} showWhere={!module} />
          ))}
        </div>
      )}
    </div>
  )
}
