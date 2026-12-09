import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'
import { reflow, resizePreview } from '../dayFlow'

/**
 * 24-hour day wheel. 0 and 24 meet at the top line, then 1, 2, 3 ... clockwise (one hour per wedge).
 * Every block of the day (sleep, meals, classes, study tasks, free time) is a coloured arc and every one of them can be
 * touched. Study tasks can be dragged or stretched from both ends; sleep, bath, meals and free time can be stretched
 * from their handle; classes, travel and calendar blocks open their details.
 */

const CX = 300
const CY = 300
const R_RIM = 294
const R_RIM_IN = 288
const R_HOUR = 286
const R_HOUR_IN = 254
const R_BLOCK = 250
const R_BLOCK_IN = 120
const R_HUB = 92
const SNAP = 5 // minutes

export const WHEEL_COLORS = {
  L0_free: '#9fb3d1',
  L1_sleep: '#5b5fc7',
  L2_latenight: '#4a4ca8',
  L2_routine: '#f2a93b',
  L3_travel: '#6b8fb5',
  L4_classes: '#8b5cf6',
  L5_calendar: '#ec4899',
  L6_life: '#ec4899',
  L7_study_academic: '#3b82f6',
  L7_study_career: '#f59e0b',
  L7_study_learning: '#10b981',
  L7_buffer: '#e8d27a',
  L7_fill_academic: '#93c5fd', // suggested slots are the pale versions of study and self-learning
  L7_fill_skill: '#86e0bd',
  L7_fill_break: '#e2e8f0',
}
// Every study task gets its own colour (stable per task id).
export const TASK_PALETTE = [
  '#3b82f6', '#f59e0b', '#10b981', '#8b5cf6', '#ec4899', '#06b6d4',
  '#f97316', '#84cc16', '#6366f1', '#ef4444', '#14b8a6', '#d946ef',
  '#0ea5e9', '#eab308', '#22c55e', '#fb7185',
]
export function taskColor(id) {
  const n = Math.abs(Number(id) || 0)
  return TASK_PALETTE[n % TASK_PALETTE.length]
}
// readable text colour for any fill
export function textOn(hex) {
  const h = hex.replace('#', '')
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16))
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.62 ? '#1b2238' : '#ffffff'
}
// darker shade
export function lighten(hex, f = 0.28) {
  const h = hex.replace('#', '')
  return '#' + [0, 2, 4].map((i) => Math.round(parseInt(h.slice(i, i + 2), 16) + (255 - parseInt(h.slice(i, i + 2), 16)) * f).toString(16).padStart(2, '0')).join('')
}
// darker shade
export function shade(hex, f = 0.62) {
  const h = hex.replace('#', '')
  return '#' + [0, 2, 4].map((i) => Math.round(parseInt(h.slice(i, i + 2), 16) * f).toString(16).padStart(2, '0')).join('')
}
export const isExtraFree = (b) => b.layer === 'L6_life' && /^free time/i.test(b.title || '')
export function blockColor(b) {
  if (b.task_id) return taskColor(b.task_id)
  if (isExtraFree(b)) return '#2dd4bf' // free time the student added
  return WHEEL_COLORS[b.layer] || '#9fb3d1'
}
const DAYPART = (h) => (h < 5 || h >= 21 ? '#6366f1' : h < 12 ? '#fbbf24' : h < 17 ? '#fb923c' : '#ec4899')
const QUIET = new Set(['L1_sleep', 'L2_latenight', 'L2_routine'])
// who is drawn on top when two overlap: a holiday banner is under the filled slots, which are under everything real
const ORDER = (b) => {
  if (b.layer === 'L5_calendar' && /^holiday/i.test(b.title || '')) return -1
  if (b.filler || b.layer === 'L0_free') return 0
  return QUIET.has(b.layer) ? 1 : b.layer.startsWith('L7_study') ? 4 : b.layer === 'L7_buffer' ? 2 : 3
}

const rad = (deg) => (deg * Math.PI) / 180
const pt = (r, deg) => [CX + r * Math.sin(rad(deg)), CY - r * Math.cos(rad(deg))]
const minToDeg = (m) => (m / 1440) * 360
const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`
const fmtDur = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ''}` : `${m}m`)

function arcPath(a0, a1, r1, r2) {
  const sweep = Math.max(0.01, Math.min(359.99, a1 - a0))
  const [x1, y1] = pt(r2, a0)
  const [x2, y2] = pt(r2, a0 + sweep)
  const [x3, y3] = pt(r1, a0 + sweep)
  const [x4, y4] = pt(r1, a0)
  const large = sweep > 180 ? 1 : 0
  return `M${x1} ${y1} A${r2} ${r2} 0 ${large} 1 ${x2} ${y2} L${x3} ${y3} A${r1} ${r1} 0 ${large} 0 ${x4} ${y4}Z`
}

const LAYER_LABEL = {
  L0_free: 'Free time',
  L1_sleep: 'Sleep',
  L2_latenight: 'Late night',
  L2_routine: 'Routine',
  L3_travel: 'Travel',
  L4_classes: 'Class',
  L5_calendar: 'Calendar',
  L6_life: 'Busy',
  L7_study_academic: 'Study',
  L7_study_career: 'Career',
  L7_study_learning: 'Self-learning',
  L7_buffer: 'Buffer',
  L7_fill_academic: 'Suggested study',
  L7_fill_skill: 'Suggested skill',
  L7_fill_break: 'Break',
}

/** Turns a timeline block into what the hover card shows. */
export function tipOf(b) {
  const dur = b.duration_min ?? b.end_min - b.start_min
  const tag = b.task_status === 'done' ? 'Done' : isExtraFree(b) ? 'Free time' : LAYER_LABEL[b.layer] || ''
  let note = b.task_id ? (b.fixed ? 'Time set by you' : 'Timed by Lakshya') : ''
  if (b.continued_from_prev_day) note = 'Continued from yesterday'
  else if (b.filler) note = b.why || ''
  else if (b.continues_past_midnight && b.continues_until_hhmm) note = `Continues until ${b.continues_until_hhmm} tomorrow`
  return {
    title: String(b.label || b.title || '').replace(/\(cont\.\)/, '').trim() || 'Free time',
    time: `${b.start_hhmm || hhmm(b.start_min)} – ${b.end_hhmm || hhmm(b.end_min)}`,
    dur: fmtDur(dur),
    tag,
    note,
    color: blockColor(b),
  }
}

/** Hover card that follows the pointer. Rendered in a portal so no parent can clip or shift it. */
export function TipCard({ tip, x, y }) {
  if (!tip || typeof document === 'undefined') return null
  const W = 280
  const left = x + 16 + W > window.innerWidth ? Math.max(8, x - W - 12) : x + 16
  const top = y + 20 + 110 > window.innerHeight ? Math.max(8, y - 110) : y + 20
  return createPortal(
    <div
      role="tooltip"
      style={{
        position: 'fixed', left, top, width: W, zIndex: 9999, pointerEvents: 'none',
        background: 'var(--pa)', color: 'var(--ink)', border: '1px solid var(--ln)', borderLeft: `4px solid ${tip.color}`,
        borderRadius: 10, padding: '10px 12px', boxShadow: '0 6px 18px rgba(15,23,42,.18)', display: 'grid', gap: 4,
      }}
    >
      <div style={{ fontWeight: 800, fontSize: 14, lineHeight: 1.25, wordBreak: 'break-word' }}>{tip.title}</div>
      <div style={{ fontWeight: 700, fontSize: 13 }}>
        {tip.time} <span style={{ opacity: 0.6, fontWeight: 600 }}>· {tip.dur}</span>
      </div>
      {(tip.tag || tip.note) && (
        <div style={{ display: 'flex', flexWrap: 'wrap', gap: 6, marginTop: 2 }}>
          {tip.tag && (
            <span style={{ background: tip.color, color: textOn(tip.color), borderRadius: 999, padding: '2px 9px', fontSize: 11, fontWeight: 800 }}>{tip.tag}</span>
          )}
          {tip.note && <span style={{ fontSize: 11, fontWeight: 700, opacity: 0.7, alignSelf: 'center' }}>{tip.note}</span>}
        </div>
      )}
    </div>,
    document.body,
  )
}

const HARD = new Set(['L1_sleep', 'L2_routine', 'L3_travel', 'L4_classes', 'L5_calendar', 'L6_life'])
const MIN_DUR = 5
const ROUTINE_TITLES = ['Bath & get ready', 'Breakfast', 'Lunch', 'Evening snacks', 'Dinner']

const flows = (b) => (b.layer === 'L2_routine' && b.title !== 'Wake up') || b.layer === 'L3_travel'

const clip = (s, n) => (s.length > n ? `${s.slice(0, Math.max(1, n - 1))}…` : s)

/**
 * Which blocks that are not study tasks can be stretched, and from which edge.
 *  - routine (bath, meals): both ends move
 *  - sleep that ends in the morning: the end is the wake-up time
 *  - sleep that starts in the evening: the start is the bedtime
 *  - late night awake (00:00-bedtime): the end moves bedtime
 *  - life/busy events, travel, classes: both ends move
 */
export function routineEditOf(b) {
  if (!b) return null
  if (b.filler) return b.fill_kind === 'break' ? null : { start: true, end: true }
  const t = String(b.title || '')
  if (b.layer === 'L2_routine') return ROUTINE_TITLES.includes(t) || t === 'Free time' ? { start: true, end: true } : null
  if (b.layer === 'L2_latenight') return { start: false, end: true }
  if (b.layer === 'L3_travel' || b.layer === 'L4_classes' || b.layer === 'L6_life') return { start: true, end: true }
  if (b.layer === 'L1_sleep') {
    if (t.startsWith('Sleep (morning)')) return { start: false, end: true } // the end is the wake-up time
    if (t.startsWith('Sleep (night)')) return b.end_min >= 1440 ? { start: true, end: false } : { start: true, end: true } // the start is bedtime
  }
  return null
}

export function stretchOf() {
  // sleep, meals and free time no longer exist on the wheel: only the student's own tasks (and the timetable) are drawn
  return null
}

export function DayWheel({ timeline, selected, onSelect, onMove, onExtend, onStretch, onRoutineResize, onEmptyClick, nowMin, pastMode, dayLabel }) {
  const svgRef = useRef(null)
  const [drag, setDrag] = useState(null) // { id, s, e, mode } for study tasks
  const [stretch, setStretch] = useState(null) // { key, s, e, delta } preview for sleep / routine / free time
  const [tip, setTip] = useState(null) // { x, y, data } hover card
  const dragRef = useRef(null)
  const [pending, setPending] = useState({}) // new positions shown at once, until the saved day arrives
  useEffect(() => setPending({}), [timeline])

  const blocks = useMemo(
    () =>
      [...timeline.blocks, ...(timeline.fill_blocks || [])]
        .filter((b) => b.end_min > b.start_min)
        .map((b) => (timeline.lunch_is_break && b.layer === 'L2_routine' && b.title === 'Lunch' ? { ...b, label: 'Lunch break' } : b))
        .sort((a, b) => ORDER(a) - ORDER(b) || a.start_min - b.start_min),
    [timeline],
  )

  const drawBlocks = useMemo(() => {
    const out = []
    for (const b of blocks) {
      let segs = [[b.start_min, b.end_min]]
      for (const o of blocks) {
        if (o === b || ORDER(o) <= ORDER(b)) continue
        const next = []
        for (const [x, y] of segs) {
          if (o.end_min <= x || o.start_min >= y) next.push([x, y])
          else {
            if (o.start_min > x) next.push([x, o.start_min])
            if (o.end_min < y) next.push([o.end_min, y])
          }
        }
        segs = next
      }
      for (const [x, y] of segs) if (y - x >= 5) out.push(x === b.start_min && y === b.end_min ? b : { ...b, start_min: x, end_min: y, key0: b.start_min })
    }
    return out
  }, [blocks])

  // a task the planner split around a meal has several pieces: its handles sit on the very first start and the very last end
  const spans = useMemo(() => {
    const m = {}
    for (const b of blocks) {
      if (!b.task_id || b.task_status === 'done') continue
      const x = m[b.task_id] || (m[b.task_id] = { s: b.start_min, e: b.end_min, mins: 0, n: 0 })
      x.s = Math.min(x.s, b.start_min)
      x.e = Math.max(x.e, b.end_min)
      x.mins += b.end_min - b.start_min
      x.n += 1
    }
    return m
  }, [blocks])

  const gid = (c) => `g${c.replace('#', '')}`
  const colors = useMemo(() => [...new Set(blocks.map((b) => blockColor(b)))], [blocks])

  const blockKey = (b) => `${b.layer}|${b.title}|${b.key0 ?? b.start_min}`
  const selBlock = selected?.kind === 'task' ? blocks.find((b) => b.task_id === selected.id) : null
  const selOther =
    selected?.kind === 'info' ? blocks.find((b) => blockKey(b) === blockKey(selected.block)) || selected.block
    : selected?.kind === 'free' ? blocks.find((b) => b.layer === 'L0_free' && b.start_min === selected.start) || null
    : null
  const selStretch = null
  const selRoutine = selOther && routineEditOf(selOther) ? selOther : null

  // ---- pointer -> minutes of the day ----
  const minuteAt = (clientX, clientY) => {
    const r = svgRef.current.getBoundingClientRect()
    const dx = clientX - (r.left + r.width / 2)
    const dy = clientY - (r.top + r.height / 2)
    let deg = (Math.atan2(dx, -dy) * 180) / Math.PI
    deg = ((deg % 360) + 360) % 360
    return (deg / 360) * 1440
  }
  const snap = (m) => Math.round(m / SNAP) * SNAP
  // time that has gone is fully locked: yesterday, and today before now. No select, drag, resize or add.
  const isLocked = (b) => pastMode === 'all' || (pastMode === 'now' && nowMin != null && b.end_min <= nowMin)

  const beginDrag = (e, b, mode) => {
    if (!b.task_id) return
    e.stopPropagation()
    if (b.task_status === 'done') {
      onSelect({ kind: 'task', id: b.task_id }) // a finished task can be opened, just not moved
      return
    }
    if (isLocked(b)) return
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    const sp = spans[b.task_id]
    const isSplit = (sp?.n || 1) > 1
    const ts = sp ? sp.s : b.start_min
    // For moving a split task, carry its combined duration; for stretching either end of ANY task, start from its real outer edges!
    const te = isSplit && mode === 'move' ? sp.s + sp.mins : (sp ? sp.e : b.end_min)
    const lateNext = Number(timeline?.next_day_late_bedtime_min || 0)

    const lo = pastMode === 'now' && nowMin != null ? Math.min(Math.ceil(nowMin / SNAP) * SNAP, ts) : 0
    // past 24:00 carries into the next day, up to a late bedtime
    const hi = mode === 'end' && lateNext > 0 ? 1440 + lateNext : 1440
    dragRef.current = {
      lo, hi, loName: 'now', hiName: 'end of day',
      isSplit: isSplit && mode !== 'move',
      id: b.task_id, mode, s0: ts, e0: te,
      m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY,
    }
    setDrag({ id: b.task_id, s: ts, e: te, mode })
  }

  // drag either end of sleep / bath / meals / free time
  const beginRoutine = (e, b, mode) => {
    const ed = routineEditOf(b)
    if (!ed || isLocked(b)) return
    e.stopPropagation()
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    let lo = 0
    let hi = 1440
    let loName = ''
    let hiName = ''
    // meals, bath, travel and free time push their neighbours; other blocks still stop at the next one
    if (!flows(b) && !b.filler) {
      for (const x of blocks) {
        if (x === b || x.filler || x.non_blocking || ['L0_free', 'L7_buffer', 'L2_latenight'].includes(x.layer)) continue
        if (x.title === 'Wake up' || /^holiday/i.test(x.title || '')) continue
        if (x.end_min <= b.start_min && x.end_min > lo) { lo = x.end_min; loName = x.title }
        if (x.start_min >= b.end_min && x.start_min < hi) { hi = x.start_min; hiName = x.title }
      }
    }
    const t = String(b.title || '')
    let sB = [0, 1440]
    let eB = [0, 1440]
    if (t.startsWith('Sleep (morning)')) eB = [120, 720]
    else if (t.startsWith('Sleep (night)')) {
      if (b.end_min >= 1440) sB = [960, 1435]
      else { sB = [0, 235]; eB = [120, 720] }
    } else if (b.layer === 'L2_latenight') {
      eB = [5, 239]
    }
    dragRef.current = { routine: true, b, mode, lo, hi, loName, hiName, sB, eB, s0: b.start_min, e0: b.end_min, m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY, cur: null }
    setStretch({ key: blockKey(b), s: b.start_min, e: b.end_min, delta: 0 })
  }

  // (old single-handle stretch, no longer used)
  const beginStretch = (e, b) => {
    const st = stretchOf(b)
    if (!st) return
    e.stopPropagation()
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    dragRef.current = { stretch: true, b, st, m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY, delta: 0 }
    setStretch({ key: blockKey(b), s: b.start_min, e: b.end_min, delta: 0 })
  }

  const onPointerMove = (e) => {
    const d = dragRef.current
    if (!d) return
    if (!d.moved && Math.hypot(e.clientX - d.x, e.clientY - d.y) < 4) return
    d.moved = true
    const m = minuteAt(e.clientX, e.clientY)
    let diff = m - d.m0
    if (diff > 720) diff -= 1440
    if (diff < -720) diff += 1440

    if (d.routine) {
      let s0 = d.s0
      let en = d.e0
      if (d.mode === 'start') {
        const want = snap(d.s0 + diff)
        s0 = Math.max(Math.max(d.lo, d.sB[0], d.e0 - 300), Math.min(d.e0 - MIN_DUR, d.sB[1], want))
      } else {
        const want = snap(d.e0 + diff)
        en = Math.min(Math.min(d.hi, d.eB[1], d.s0 + 300), Math.max(d.s0 + MIN_DUR, d.eB[0], want))
      }
      d.cur = { s: s0, e: en }
      setStretch({ key: blockKey(d.b), s: s0, e: en, delta: 0 })
      return
    }

    if (d.stretch) {
      const delta = Math.max(d.st.min, Math.min(d.st.max, snap(diff)))
      d.delta = delta
      const s = d.st.edge === 'start' ? d.b.start_min + delta : d.b.start_min
      const en = d.st.edge === 'end' ? d.b.end_min + delta : d.b.end_min
      setStretch({ key: blockKey(d.b), s, e: en, delta })
      return
    }

    let s = d.s0
    let en = d.e0
    let limited = ''
    if (d.mode === 'start') {
      const want = snap(d.s0 + diff)
      s = Math.max(d.lo, Math.min(d.e0 - MIN_DUR, want))
      if (want < d.lo) limited = `stops at ${d.loName || 'start of day'}`
    } else if (d.mode === 'end') {
      const want = snap(d.e0 + diff)
      en = Math.min(d.hi, Math.max(d.s0 + MIN_DUR, want))
      if (want > d.hi) limited = `stops at ${d.hiName || 'end of day'}`
    } else {
      const dur = d.e0 - d.s0
      const want = snap(d.s0 + diff)
      s = Math.max(d.lo, Math.min(d.hi - dur, want))
      en = s + dur
      if (want !== s) limited = 'free time only'
    }
    d.cur = { s, e: en }
    setDrag({ id: d.id, s, e: en, mode: d.mode, limited })
  }

  const onPointerUp = () => {
    const d = dragRef.current
    dragRef.current = null
    if (!d) return
    if (d.moved) setPending(ripple)
    if (d.routine) {
      setStretch(null)
      if (d.moved && d.cur && (d.cur.s !== d.s0 || d.cur.e !== d.e0)) onRoutineResize?.(d.b, d.cur.s, d.cur.e)
      return
    }
    if (d.stretch) {
      setStretch(null)
      if (d.moved && d.delta) {
        // start-edge handles (bedtime) grow the block when dragged earlier, so the change is the opposite sign
        onStretch?.(d.b, d.st.edge === 'start' ? -d.delta : d.delta)
      }
      return
    }
    const cur = d.cur
    setDrag(null)
    if (!d.moved) {
      onSelect({ kind: 'task', id: d.id })
      return
    }
    if (cur && (cur.s !== d.s0 || cur.e !== d.e0)) {
      if (d.isSplit && onExtend) {
        const delta = d.mode === 'start' ? (d.s0 - cur.s) : (cur.e - d.e0)
        if (Math.abs(delta) >= 5) onExtend(d.id, delta, d.mode)
      } else {
        onMove(d.id, cur.s, cur.e)
      }
    }
  }

  const fmtDragEnd = (m) => (m > 1440 ? `${hhmm(m % 1440)} (+1d)` : hhmm(m))
  const hubTitle = stretch
    ? { a: `${hhmm(stretch.s)} – ${hhmm(stretch.e)}`, b: fmtDur(stretch.e - stretch.s) }
    : drag
      ? { a: `${hhmm(drag.s)} – ${fmtDragEnd(drag.e)}`, b: drag.limited ? clip(drag.limited, 16) : fmtDur(drag.e - drag.s) }
      : selected?.kind === 'task' && selBlock
        ? { a: `${selBlock.start_hhmm} – ${selBlock.end_hhmm}`, b: fmtDur(selBlock.duration_min) }
        : selOther
          ? { a: `${selOther.start_hhmm || hhmm(selOther.start_min)} – ${selOther.end_hhmm || hhmm(selOther.end_min)}`, b: clip(String(selOther.title || 'Free time').replace(/\(cont\.\)/, ''), 18) }
          : nowMin != null
            ? { a: hhmm(nowMin), b: 'now' }
            : { a: dayLabel || timeline.weekday.slice(0, 3), b: dayLabel ? `${timeline.weekday.slice(0, 3)} ${timeline.date.slice(5)}` : timeline.date.slice(5) }

  const labelFor = (b, a0, a1, rIn, rOut, small) => {
    const dur = b.end_min - b.start_min
    const rm = (rIn + rOut) / 2
    const thick = (dur / 1440) * 2 * Math.PI * rm // width of the arc, where the letters stack sideways
    const fs = small ? 9.5 : thick >= 44 ? 13 : thick >= 30 ? 11.5 : 10
    if (thick < fs + 5) return null // too narrow: the hover card still shows it
    const mid = (a0 + a1) / 2
    const [tx, ty] = pt(rm, mid)
    const flip = mid >= 180
    const rotate = flip ? mid + 90 : mid - 90
    const maxChars = Math.floor((rOut - rIn - 12) / (fs * 0.6))
    if (maxChars < 3) return null
    return (
      <text
        x={tx}
        y={ty}
        transform={`rotate(${rotate} ${tx} ${ty})`}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={fs}
        fontWeight="700"
        fill={textOn(blockColor(b))}
        style={{ pointerEvents: 'none' }}
      >
        {clip((b.label || b.title).replace(/\(cont\.\)/, '↪'), maxChars)}
      </text>
    )
  }

  // live preview: the same postpone / prepone rule the server applies on release
  const ripple = useMemo(() => {
    const live = drag
      ? { key: drag.id, s: drag.s, e: Math.min(1440, drag.e) }
      : stretch && dragRef.current?.b && flows(dragRef.current.b)
        ? { key: dragRef.current.b.title, s: stretch.s, e: stretch.e }
        : null
    if (!live) return {}
    const items = {}
    const walls = []
    for (const x of blocks) {
      const key = x.task_id || x.title
      const past = nowMin != null && x.end_min <= nowMin && key !== live.key
      if (!past && ((x.task_id && x.task_status !== 'done') || flows(x))) {
        const sp = x.task_id ? spans[x.task_id] : null
        items[key] = sp ? [sp.s, sp.s + sp.mins] : [x.start_min, x.end_min]
      } else if (x.task_id || ['L4_classes', 'L6_life'].includes(x.layer) || (x.layer === 'L5_calendar' && !/^holiday/i.test(x.title || ''))) {
        walls.push([x.start_min, x.end_min])
      }
    }
    if (!items[live.key]) return {}
    for (const [k, [a, z]] of Object.entries(items)) {
      if (k !== String(live.key) && Number.isNaN(Number(k)) && walls.some(([u, v]) => a < v && u < z)) delete items[k]
    }
    const floor = nowMin == null ? 0 : Math.min(nowMin, items[live.key][0], live.s)
    // stretching or shrinking a task (no meal or bedtime in its way): the same rule the server uses, so the preview is what you get
    const cur = items[live.key]
    const soft = blocks.filter((x) => !x.task_id && ['L2_routine', 'L3_travel', 'L1_sleep'].includes(x.layer))
    if (/^\d+$/.test(String(live.key)) && live.e - live.s !== cur[1] - cur[0] && !soft.some((x) => x.start_min < live.e && live.s < x.end_min)) {
      const night = blocks.filter((x) => x.layer === 'L1_sleep' && x.start_min >= 720).map((x) => x.start_min)
      const taskItems = Object.fromEntries(Object.entries(items).filter(([k]) => /^\d+$/.test(k)))
      const allWalls = [...walls, ...soft.map((x) => [x.start_min, x.end_min])]
      const r = resizePreview(taskItems, String(live.key), live.s, live.e, allWalls, timeline.break_minutes ?? 15, night.length ? Math.min(...night) : 1440, floor)
      if (r) return r
    }
    return reflow(items, String(live.key), live.s, live.e, walls, floor) || {}
  }, [drag, stretch, blocks, spans, nowMin, timeline.break_minutes])

  const posOf = (b) => {
    const key = b.task_id || (flows(b) ? b.title : '')
    return ripple[key] || (drag || stretch ? undefined : pending[key])
  }
  // while blocks are on the move, shade whatever they leave open so the ring never shows a hole
  const live = Object.keys(ripple).length > 0 || Object.keys(pending).length > 0
  const gaps = []
  if (live && timeline.fill_blocks?.length) {
    let cur = 0
    const taken = blocks.filter((b) => !b.filler && !b.non_blocking && !/^holiday/i.test(b.title || '')).map((b) => posOf(b) || [b.start_min, b.end_min]).sort((a, b) => a[0] - b[0])
    for (const [s, e] of [...taken, [1440, 1440]]) {
      if (s - cur >= 5) gaps.push([cur, s])
      cur = Math.max(cur, e)
    }
  }

  const renderBlock = (b, i) => {
    const isDragged = drag && drag.id === b.task_id
    if (isDragged && spans[b.task_id]?.n > 1 && drag.mode === 'move' && b.start_min !== spans[b.task_id].s) return null
    const isStretched = stretch && stretch.key === blockKey(b) && b.key0 == null
    const s1 = isDragged ? (drag.mode === 'end' && spans[b.task_id]?.n > 1 ? b.start_min : drag.s) : isStretched ? stretch.s : b.start_min
    const rawE1 = isDragged ? (drag.mode === 'start' && spans[b.task_id]?.n > 1 ? b.end_min : drag.e) : isStretched ? stretch.e : b.end_min
    const rp = posOf(b)
    const keepRaw = isDragged && drag.e > 1440
    const s = rp && !keepRaw ? rp[0] : s1
    const rawE = rp && !keepRaw ? rp[1] : rawE1
    const e = Math.min(1440, rawE)
    const overMidnight = isDragged && rawE > 1440 ? rawE - 1440 : 0
    const a0 = minToDeg(s)
    const a1 = minToDeg(e)
    const color = blockColor(b)
    const task = !!b.task_id
    const done = b.task_status === 'done'
    const isSel =
      (selected?.kind === 'task' && selected.id === b.task_id) ||
      (selected?.kind === 'free' && b.layer === 'L0_free' && selected.start === b.start_min) ||
      (selected?.kind === 'info' && blockKey(selected.block) === blockKey(b))
    const free = b.layer === 'L0_free'
    const locked = isLocked(b)
    const rIn = R_BLOCK_IN
    const rOut = R_BLOCK
    return (
      <g key={`${i}-${b.start_min}-${b.layer}`}>
        <path
          d={arcPath(a0, a1, rIn, rOut)}
          fill={free ? color : `url(#${gid(color)})`}
          fillOpacity={done ? 0.4 : free ? 0.18 : 1}
          stroke={isSel ? 'var(--ink)' : free ? color : 'var(--pa)'}
          strokeOpacity={free && !isSel ? 0.7 : 1}
          strokeWidth={isSel ? 3 : free ? 1.2 : 2}
          filter={isSel ? 'url(#lift)' : undefined}
          strokeDasharray={free && !isSel ? '3 4' : undefined}
          strokeLinejoin="round"
          style={{ cursor: locked ? 'not-allowed' : task && !done ? (isSel ? 'grab' : 'pointer') : 'pointer', touchAction: 'none' }}
          onPointerDown={task && !locked ? (ev) => beginDrag(ev, b, 'move') : undefined}
          onPointerEnter={(ev) => ev.pointerType === 'mouse' && setTip({ x: ev.clientX, y: ev.clientY, data: tipOf(b) })}
          onPointerMove={(ev) => ev.pointerType === 'mouse' && setTip((t) => (t ? { ...t, x: ev.clientX, y: ev.clientY } : { x: ev.clientX, y: ev.clientY, data: tipOf(b) }))}
          onPointerLeave={() => setTip(null)}
          onClick={!task && !locked ? () => (free ? onSelect({ kind: 'free', start: b.start_min, end: b.end_min }) : onSelect({ kind: 'info', block: b })) : undefined}
        />
        {overMidnight > 0 && (
          <path
            d={arcPath(0, minToDeg(overMidnight), rIn, rOut)}
            fill={`url(#${gid(color)})`}
            fillOpacity={0.78}
            stroke="var(--ink)"
            strokeWidth={2.5}
            strokeDasharray="4 3"
            style={{ pointerEvents: 'none' }}
          />
        )}
        {labelFor({ ...b, start_min: s, end_min: e }, a0, a1, rIn, rOut, false)}
      </g>
    )
  }

  // handles on the selected (or dragged) study task
  const handleBlock = drag ? { s: drag.s, e: drag.e, b: blocks.find((x) => x.task_id === drag.id) } : selBlock && selBlock.task_status !== 'done' && !isLocked(selBlock) ? { s: spans[selBlock.task_id]?.s ?? selBlock.start_min, e: spans[selBlock.task_id]?.e ?? selBlock.end_min, b: selBlock } : null

  const handle = (key, mode, m, onDown, label, radius, color) => {
    const deg = minToDeg(((m % 1440) + 1440) % 1440)
    const [x, y] = pt(radius, deg)
    const [x1, y1] = pt(R_BLOCK, deg)
    const [x2, y2] = pt(R_BLOCK_IN, deg)
    const c = color || 'var(--ink)'
    // a slim grip that sits on the edge of the block, with an arrow pointing the way it stretches
    return (
      <g key={key} style={{ cursor: 'ew-resize', touchAction: 'none' }} onPointerDown={onDown}>
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="transparent" strokeWidth="28" />
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#ffffff" strokeWidth="3" strokeLinecap="butt" />
        <g transform={`translate(${x} ${y}) rotate(${deg})`} filter="url(#lift)">
          <rect x="-9" y="-12" width="18" height="24" rx="6" fill="#ffffff" stroke={c} strokeWidth="2" />
          <path d={mode === 'start' ? 'M2.5 -4.5 L-2.5 0 L2.5 4.5' : 'M-2.5 -4.5 L2.5 0 L-2.5 4.5'} fill="none" stroke={c} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
        </g>
        <title>{label}</title>
      </g>
    )
  }

  return (
    <div
      style={{
        position: 'relative', margin: '0 auto', width: '100%', maxWidth: 640, padding: 8, borderRadius: 20,
        background: 'linear-gradient(145deg, color-mix(in srgb, #6366f1 10%, var(--pa)) 0%, var(--pa) 45%, color-mix(in srgb, #ec4899 8%, var(--pa)) 100%)',
        border: '1px solid var(--ln)', boxShadow: '0 2px 4px rgba(15,23,42,.06), 0 10px 28px rgba(79,70,229,.10)',
      }}
    >
      <svg
        ref={svgRef}
        viewBox="0 0 600 600"
        style={{ display: 'block', width: '100%', height: 'auto', userSelect: 'none', touchAction: 'none' }}
        role="img"
        aria-label="24 hour day wheel"
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <defs>
          {colors.map((c) => (
            <linearGradient key={c} id={gid(c)} x1="0" y1="0" x2="1" y2="1">
              <stop offset="0%" stopColor={lighten(c, 0.3)} />
              <stop offset="100%" stopColor={c} />
            </linearGradient>
          ))}
          <linearGradient id="hubring" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#3b82f6" />
            <stop offset="50%" stopColor="#8b5cf6" />
            <stop offset="100%" stopColor="#ec4899" />
          </linearGradient>
          <filter id="lift" x="-30%" y="-30%" width="160%" height="160%">
            <feDropShadow dx="0" dy="1.5" stdDeviation="2.2" floodColor="#0f172a" floodOpacity="0.35" />
          </filter>
        </defs>

        <g>
          {/* rim: a coloured ring that follows the day (night, morning, afternoon, evening) */}
          <circle cx={CX} cy={CY} r={R_RIM} fill="none" stroke="url(#hubring)" strokeWidth="5" strokeOpacity="0.85" />
          {Array.from({ length: 96 }).map((_, i) => {
            const major = i % 4 === 0
            const [x1, y1] = pt(R_HOUR_IN + 1, i * 3.75)
            const [x2, y2] = pt(R_HOUR_IN + (major ? 7 : 4), i * 3.75)
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="var(--mut)" strokeOpacity={major ? 0.8 : 0.4} strokeWidth={major ? 1.4 : 1} />
          })}

          {/* 24 hour wedges */}
          {Array.from({ length: 24 }).map((_, h) => (
            <path key={h} d={arcPath(h * 15, (h + 1) * 15, R_HOUR_IN, R_HOUR)} fill={DAYPART(h)} fillOpacity="0.28" stroke="var(--pa)" strokeWidth="1" />
          ))}

          {/* block ring base */}
          <circle
            cx={CX}
            cy={CY}
            r={(R_BLOCK + R_BLOCK_IN) / 2}
            fill="none"
            stroke="rgba(120,135,175,.12)"
            strokeWidth={R_BLOCK - R_BLOCK_IN}
            style={{ cursor: onEmptyClick ? 'copy' : 'default' }}
            onClick={(ev) => {
              if (!onEmptyClick) return
              const m = Math.min(1435, Math.floor(snap(minuteAt(ev.clientX, ev.clientY)) / SNAP) * SNAP)
              if (pastMode === 'all' || (pastMode === 'now' && nowMin != null && m < nowMin)) return
              onEmptyClick(m)
            }}
          >
            <title>Tap an empty part of the wheel to add a task there</title>
          </circle>

          {gaps.map(([s, e]) => (
            <path key={s} d={arcPath(minToDeg(s), minToDeg(e), R_BLOCK_IN, R_BLOCK)} fill={WHEEL_COLORS.L7_fill_academic} stroke="var(--pa)" strokeWidth="2" />
          ))}
          {(live ? drawBlocks.filter((b) => !b.filler) : drawBlocks).map(renderBlock)}

          {/* time that has already gone: all of yesterday, or today up to now. Tomorrow stays clear. */}
          {pastMode === 'all' && (
            <circle cx={CX} cy={CY} r={(R_BLOCK + R_BLOCK_IN) / 2} fill="none" stroke="#1e293b" strokeOpacity="0.72" strokeWidth={R_BLOCK - R_BLOCK_IN} style={{ pointerEvents: 'none' }} />
          )}
          {pastMode === 'now' && nowMin != null && nowMin > 0 && (
            <path d={arcPath(0, minToDeg(Math.min(1439, nowMin)), R_BLOCK_IN, R_BLOCK)} fill="#1e293b" fillOpacity="0.72" style={{ pointerEvents: 'none' }} />
          )}

          {/* hour numbers sit on the hour lines: 0/24 at the top line, then 1, 2, 3 ... */}
          {Array.from({ length: 24 }).map((_, h) => {
            const [x, y] = pt((R_HOUR + R_HOUR_IN) / 2, h * 15)
            return (
              <g key={h} style={{ pointerEvents: 'none' }}>
                {h === 0 ? (
                  <>
                    <text x={x} y={y - 4} textAnchor="middle" dominantBaseline="central" fontSize="12" fontWeight="800" fill="var(--ink)">0</text>
                    <text x={x} y={y + 8} textAnchor="middle" dominantBaseline="central" fontSize="9" fontWeight="600" fill="var(--mut)">24</text>
                  </>
                ) : (
                  <text x={x} y={y + 0.5} textAnchor="middle" dominantBaseline="central" fontSize="13" fontWeight={h % 6 === 0 ? 800 : 600} fill={h % 6 === 0 ? 'var(--ink)' : 'var(--mut)'}>{h}</text>
                )}
              </g>
            )
          })}

          {/* NOW needle */}
          {nowMin != null && (
            <g style={{ pointerEvents: 'none' }}>
              <line x1={pt(R_HUB, minToDeg(nowMin))[0]} y1={pt(R_HUB, minToDeg(nowMin))[1]} x2={pt(R_HOUR, minToDeg(nowMin))[0]} y2={pt(R_HOUR, minToDeg(nowMin))[1]} stroke="#e0556f" strokeWidth="2" strokeLinecap="round" />
              <circle cx={pt(R_BLOCK + 2, minToDeg(nowMin))[0]} cy={pt(R_BLOCK + 2, minToDeg(nowMin))[1]} r="5.5" fill="#e0556f" stroke="#fff" strokeWidth="2" />
            </g>
          )}

          {/* the < > resize handles appear only on the task you click, never on all of them by default */}
          {handleBlock && handleBlock.b &&
            [['start', handleBlock.s], ['end', handleBlock.e]].map(([mode, m]) =>
              handle(mode, mode, m, (ev) => beginDrag(ev, handleBlock.b, mode), mode === 'start' ? 'Drag to change the start time' : 'Drag to change the end time', (R_BLOCK + R_BLOCK_IN) / 2, blockColor(handleBlock.b)),
            )}

          {/* same for a routine block (sleep, bath, meals, free time): handles only while it is selected */}
          {!handleBlock && selRoutine && !isLocked(selRoutine) && (() => {
            const ed = routineEditOf(selRoutine)
            const live = stretch && stretch.key === blockKey(selRoutine)
            const sM = live ? stretch.s : selRoutine.start_min
            const eM = live ? stretch.e : selRoutine.end_min
            return [['start', sM], ['end', eM]]
              .filter(([mode]) => ed[mode])
              .map(([mode, m]) => handle(`rt-${mode}`, mode, m, (ev) => beginRoutine(ev, selRoutine, mode), mode === 'start' ? 'Drag to change the start time' : 'Drag to change the end time', (R_BLOCK + R_BLOCK_IN) / 2, blockColor(selRoutine)))
          })()}
        </g>

        {/* hub: a plain disc with the time */}
        <circle cx={CX} cy={CY} r={R_HUB} fill="var(--pa)" stroke="url(#hubring)" strokeWidth="4" filter="url(#lift)" />
        <text x={CX} y={CY - 8} textAnchor="middle" dominantBaseline="central" fontSize="22" fontWeight="700" fill="var(--ink)" style={{ pointerEvents: 'none' }}>{hubTitle.a}</text>
        <text x={CX} y={CY + 19} textAnchor="middle" dominantBaseline="central" fontSize="13" fontWeight="600" fill="var(--mut)" style={{ pointerEvents: 'none' }}>{hubTitle.b}</text>
      </svg>

      {tip && !drag && !stretch && <TipCard tip={tip.data} x={tip.x} y={tip.y} />}
    </div>
  )
}
