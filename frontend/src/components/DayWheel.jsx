import { useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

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
const ORDER = (layer) => (layer === 'L0_free' ? 0 : QUIET.has(layer) ? 1 : layer.startsWith('L7_study') ? 4 : layer === 'L7_buffer' ? 2 : 3)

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
}

/** Turns a timeline block into what the hover card shows. */
export function tipOf(b) {
  const dur = b.duration_min ?? b.end_min - b.start_min
  const tag = b.task_status === 'done' ? 'Done' : isExtraFree(b) ? 'Free time' : LAYER_LABEL[b.layer] || ''
  return {
    title: String(b.title || '').replace(/\(cont\.\)/, '').trim() || 'Free time',
    time: `${b.start_hhmm || hhmm(b.start_min)} – ${b.end_hhmm || hhmm(b.end_min)}`,
    dur: fmtDur(dur),
    tag,
    note: b.task_id ? (b.fixed ? 'Time set by you' : 'Timed by Lakshya') : '',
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

const HARD = new Set(['L3_travel', 'L4_classes', 'L5_calendar', 'L6_life'])
const MIN_DUR = 5
const ROUTINE_TITLES = ['Bath & get ready', 'Breakfast', 'Lunch', 'Evening snacks', 'Dinner']

const clip = (s, n) => (s.length > n ? `${s.slice(0, Math.max(1, n - 1))}…` : s)

/**
 * Which blocks that are not study tasks can be stretched, and from which edge.
 *  - routine (bath, meals): the end moves, the block gets longer or shorter
 *  - sleep that ends in the morning: the end is the wake-up time
 *  - sleep that starts in the evening: the start is the bedtime
 *  - free time: the end moves, giving extra free time
 */
export function routineEditOf(b) {
  if (!b) return null
  const t = String(b.title || '')
  if (b.layer === 'L2_routine') return ROUTINE_TITLES.includes(t) || t === 'Free time' ? { start: true, end: true } : null
  if (b.layer === 'L3_travel' || b.layer === 'L4_classes') return { start: true, end: true } // travel to college, travel home, timetable classes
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

export function DayWheel({ timeline, selected, onSelect, onMove, onStretch, onRoutineResize, onEmptyClick, nowMin }) {
  const svgRef = useRef(null)
  const [drag, setDrag] = useState(null) // { id, s, e, mode } for study tasks
  const [stretch, setStretch] = useState(null) // { key, s, e, delta } preview for sleep / routine / free time
  const [tip, setTip] = useState(null) // { x, y, data } hover card
  const dragRef = useRef(null)

  const blocks = useMemo(
    () => [...timeline.blocks].filter((b) => b.end_min > b.start_min).sort((a, b) => ORDER(a.layer) - ORDER(b.layer) || a.start_min - b.start_min),
    [timeline],
  )

  const drawBlocks = useMemo(() => {
    const out = []
    for (const b of blocks) {
      let segs = [[b.start_min, b.end_min]]
      for (const o of blocks) {
        if (o === b || ORDER(o.layer) <= ORDER(b.layer)) continue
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

  const beginDrag = (e, b, mode) => {
    if (!b.task_id) return
    e.stopPropagation()
    if (b.task_status === 'done') {
      onSelect({ kind: 'task', id: b.task_id }) // a finished task can be opened, just not moved
      return
    }
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    // the free gap around this task: it cannot cross a class, travel, calendar event or busy block
    const sp = spans[b.task_id]
    const ts = sp ? sp.s : b.start_min
    const te = sp ? (sp.n > 1 ? sp.s + sp.mins : sp.e) : b.end_min // a split task becomes one piece of the same length
    let lo = 0
    let hi = 1440
    let loName = ''
    let hiName = ''
    for (const x of blocks) {
      if (!HARD.has(x.layer) || x.task_id === b.task_id) continue
      if (x.end_min <= ts && x.end_min > lo) { lo = x.end_min; loName = x.title }
      if (x.start_min >= te && x.start_min < hi) { hi = x.start_min; hiName = x.title }
    }
    dragRef.current = {
      lo, hi, loName, hiName,
      id: b.task_id, mode, s0: ts, e0: te,
      m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY,
    }
    setDrag({ id: b.task_id, s: ts, e: te, mode })
  }

  // drag either end of sleep / bath / meals / free time
  const beginRoutine = (e, b, mode) => {
    const ed = routineEditOf(b)
    if (!ed) return
    e.stopPropagation()
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    let lo = 0
    let hi = 1440
    let loName = ''
    let hiName = ''
    for (const x of blocks) {
      if (x === b || x.layer === 'L0_free' || x.layer === 'L7_buffer' || x.layer === 'L2_latenight' || x.layer.startsWith('L7_study')) continue
      if (x.title === 'Wake up' || /^holiday/i.test(x.title || '') || x.non_blocking) continue
      if (x.end_min <= b.start_min && x.end_min > lo) { lo = x.end_min; loName = x.title }
      if (x.start_min >= b.end_min && x.start_min < hi) { hi = x.start_min; hiName = x.title }
    }
    const t = String(b.title || '')
    let sB = [0, 1440]
    let eB = [0, 1440]
    if (t.startsWith('Sleep (morning)')) eB = [120, 720]
    else if (t.startsWith('Sleep (night)')) {
      if (b.end_min >= 1440) sB = [960, 1435]
      else { sB = [0, 235]; eB = [120, 720] }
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
    if (cur && (cur.s !== d.s0 || cur.e !== d.e0)) onMove(d.id, cur.s, cur.e)
  }

  const hubTitle = stretch
    ? { a: `${hhmm(stretch.s)} – ${hhmm(stretch.e)}`, b: fmtDur(stretch.e - stretch.s) }
    : drag
      ? { a: `${hhmm(drag.s)} – ${hhmm(drag.e)}`, b: drag.limited ? clip(drag.limited, 16) : fmtDur(drag.e - drag.s) }
      : selected?.kind === 'task' && selBlock
        ? { a: `${selBlock.start_hhmm} – ${selBlock.end_hhmm}`, b: fmtDur(selBlock.duration_min) }
        : selOther
          ? { a: `${selOther.start_hhmm || hhmm(selOther.start_min)} – ${selOther.end_hhmm || hhmm(selOther.end_min)}`, b: clip(String(selOther.title || 'Free time').replace(/\(cont\.\)/, ''), 18) }
          : nowMin != null
            ? { a: hhmm(nowMin), b: 'now' }
            : { a: timeline.weekday.slice(0, 3), b: timeline.date.slice(5) }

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
        {clip(b.title.replace(/\(cont\.\)/, '↪'), maxChars)}
      </text>
    )
  }

  const renderBlock = (b, i) => {
    const isDragged = drag && drag.id === b.task_id
    if (isDragged && spans[b.task_id]?.n > 1 && b.start_min !== spans[b.task_id].s) return null
    const isStretched = stretch && stretch.key === blockKey(b) && b.key0 == null
    const s = isDragged ? drag.s : isStretched ? stretch.s : b.start_min
    const e = isDragged ? drag.e : isStretched ? stretch.e : b.end_min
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
          style={{ cursor: task && !done ? (isSel ? 'grab' : 'pointer') : 'pointer', touchAction: 'none' }}
          onPointerDown={task ? (ev) => beginDrag(ev, b, 'move') : undefined}
          onPointerEnter={(ev) => ev.pointerType === 'mouse' && setTip({ x: ev.clientX, y: ev.clientY, data: tipOf(b) })}
          onPointerMove={(ev) => ev.pointerType === 'mouse' && setTip((t) => (t ? { ...t, x: ev.clientX, y: ev.clientY } : { x: ev.clientX, y: ev.clientY, data: tipOf(b) }))}
          onPointerLeave={() => setTip(null)}
          onClick={!task ? () => (free ? onSelect({ kind: 'free', start: b.start_min, end: b.end_min }) : onSelect({ kind: 'info', block: b })) : undefined}
        />
        {labelFor({ ...b, start_min: s, end_min: e }, a0, a1, rIn, rOut, false)}
        {task && b.fixed && !isDragged && (
          <circle cx={pt(R_BLOCK - 7, (a0 + a1) / 2)[0]} cy={pt(R_BLOCK - 7, (a0 + a1) / 2)[1]} r="3.2" fill="#fff" stroke="#1b2238" strokeWidth="1.2" style={{ pointerEvents: 'none' }} />
        )}
      </g>
    )
  }

  // handles on the selected (or dragged) study task
  const handleBlock = drag ? { s: drag.s, e: drag.e, b: blocks.find((x) => x.task_id === drag.id) } : selBlock && selBlock.task_status !== 'done' ? { s: spans[selBlock.task_id]?.s ?? selBlock.start_min, e: spans[selBlock.task_id]?.e ?? selBlock.end_min, b: selBlock } : null

  const handle = (key, mode, m, onDown, label, radius, color) => {
    const deg = minToDeg(m)
    const [x, y] = pt(radius, deg)
    const [x1, y1] = pt(R_BLOCK + 3, deg)
    const [x2, y2] = pt(R_BLOCK_IN - 3, deg)
    return (
      <g key={key} style={{ cursor: 'ew-resize', touchAction: 'none' }} onPointerDown={onDown}>
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="transparent" strokeWidth="30" />
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#ffffff" strokeWidth="5" strokeLinecap="round" />
        <line x1={x1} y1={y1} x2={x2} y2={y2} stroke={color || 'var(--ink)'} strokeWidth="2" strokeLinecap="round" />
        <circle cx={x} cy={y} r="14" fill="#ffffff" stroke={color || 'var(--ink)'} strokeWidth="3.5" filter="url(#lift)" />
        <path d={mode === 'start' ? 'M2.5 -5 L-3 0 L2.5 5' : 'M-2.5 -5 L3 0 L-2.5 5'} transform={`translate(${x} ${y}) rotate(${deg})`} fill="none" stroke={color || 'var(--ink)'} strokeWidth="2.6" strokeLinecap="round" strokeLinejoin="round" />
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
            onClick={(ev) => onEmptyClick && onEmptyClick(Math.min(1435, Math.floor(snap(minuteAt(ev.clientX, ev.clientY)) / SNAP) * SNAP))}
          >
            <title>Tap an empty part of the wheel to add a task there</title>
          </circle>

          {drawBlocks.map(renderBlock)}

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

          {/* grips: every study task shows a handle at its start and at its end, ready to drag without selecting it first */}
          {Object.entries(spans).map(([id, sp]) => {
            const tb = blocks.find((x) => x.task_id === Number(id))
            if (!tb || tb.task_status === 'done' || (drag && drag.id === tb.task_id) || (selected?.kind === 'task' && selected.id === tb.task_id)) return null
            const a0 = minToDeg(sp.s)
            const a1 = minToDeg(sp.e)
            const inset = 3.2
            if (a1 - a0 < 12) return null // shorter than ~48 min: select it to get the bigger handles
            const col = blockColor(tb)
            return [['start', a0 + inset, 'Drag to change the start time'], ['end', a1 - inset, 'Drag to change the end time']].map(([mode, a, label]) => {
              const [x, y] = pt((R_BLOCK + R_BLOCK_IN) / 2, a)
              return (
                <g key={`${id}-${mode}`} style={{ cursor: 'ew-resize', touchAction: 'none' }} onPointerDown={(ev) => beginDrag(ev, tb, mode)}>
                  <circle cx={x} cy={y} r="14" fill="transparent" />
                  <circle cx={x} cy={y} r="7.5" fill="#ffffff" stroke={col} strokeWidth="2.5" filter="url(#lift)" />
                  <path d={mode === 'start' ? 'M1.8 -3.4 L-1.8 0 L1.8 3.4' : 'M-1.8 -3.4 L1.8 0 L-1.8 3.4'} transform={`translate(${x} ${y}) rotate(${a})`} fill="none" stroke={col} strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
                  <title>{label}</title>
                </g>
              )
            })
          })}

          {/* resize handles: study task (both ends) */}
          {handleBlock && handleBlock.b &&
            [['start', handleBlock.s], ['end', handleBlock.e]].map(([mode, m]) =>
              handle(mode, mode, m, (ev) => beginDrag(ev, handleBlock.b, mode), mode === 'start' ? 'Drag to change the start time' : 'Drag to change the end time', (R_BLOCK + R_BLOCK_IN) / 2, blockColor(handleBlock.b)),
            )}

          {/* grips on every routine block (sleep, bath, meals, free time): drag either end */}
          {blocks.map((rb, ri) => {
            const ed = routineEditOf(rb)
            if (!ed || (selRoutine && blockKey(selRoutine) === blockKey(rb)) || (stretch && stretch.key === blockKey(rb))) return null
            const a0 = minToDeg(rb.start_min)
            const a1 = minToDeg(rb.end_min)
            if (a1 - a0 < 12) return null // shorter than ~48 min: tap it to get the bigger handles
            const col = blockColor(rb)
            return [['start', a0 + 3.2, 'Drag to change the start time'], ['end', a1 - 3.2, 'Drag to change the end time']]
              .filter(([mode]) => ed[mode])
              .map(([mode, a, label]) => {
                const [x, y] = pt((R_BLOCK + R_BLOCK_IN) / 2, a)
                return (
                  <g key={`r${ri}-${mode}`} style={{ cursor: 'ew-resize', touchAction: 'none' }} onPointerDown={(ev) => beginRoutine(ev, rb, mode)}>
                    <circle cx={x} cy={y} r="14" fill="transparent" />
                    <circle cx={x} cy={y} r="7.5" fill="#ffffff" stroke={col} strokeWidth="2.5" filter="url(#lift)" />
                    <path d={mode === 'start' ? 'M1.8 -3.4 L-1.8 0 L1.8 3.4' : 'M-1.8 -3.4 L1.8 0 L-1.8 3.4'} transform={`translate(${x} ${y}) rotate(${a})`} fill="none" stroke={col} strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round" />
                    <title>{label}</title>
                  </g>
                )
              })
          })}

          {/* big handles on the selected routine block: both ends */}
          {!handleBlock && selRoutine && (() => {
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
