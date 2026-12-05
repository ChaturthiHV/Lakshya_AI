import { useState } from 'react'
import { useApp } from '../context/AppContext'
import { Icon } from '../ui'
import { starKey, toggleStar, useStarKeys } from '../stars'

/**
 * Star / un-star one doubt, quiz question or flashcard.
 *   type: 'doubt' | 'quiz_question' | 'flashcard'
 *   text: the text that identifies the item (question / prompt / card front)
 *   payload: everything needed to show it later in the Starred section
 */
export function StarButton({ type, text, subjectId, moduleId, title, payload, compact = false, className = '' }) {
  const { toast } = useApp()
  const keys = useStarKeys()
  const [busy, setBusy] = useState(false)
  const ref_key = starKey(type, moduleId, text)
  const on = ref_key in keys

  const click = async (e) => {
    e.stopPropagation()
    if (busy) return
    setBusy(true)
    try {
      const nowOn = await toggleStar({
        item_type: type,
        ref_key,
        subject_id: subjectId || null,
        module_id: moduleId || null,
        title: String(title || text || '').slice(0, 280),
        payload: payload || {},
      })
      toast(nowOn ? 'Starred. Find it in the Starred section' : 'Removed from Starred')
    } catch (ex) {
      toast(ex.message || 'Could not update star')
    } finally {
      setBusy(false)
    }
  }

  return (
    <button
      type="button"
      onClick={click}
      disabled={busy}
      aria-pressed={on}
      aria-label={on ? 'Remove from starred' : 'Add to starred'}
      title={on ? 'Remove from starred' : 'Star this to find it later'}
      className={`btn s ${on ? '' : 'g'} no-pdf ${className}`}
      style={on ? { background: '#ffd43b', color: '#0e1a4f' } : undefined}
    >
      <Icon name="star" fill={on} />
      {compact ? '' : on ? ' Starred' : ' Star'}
    </button>
  )
}
