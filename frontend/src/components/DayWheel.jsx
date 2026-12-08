import { useEffect, useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

/**
 * 24-hour day wheel. 0 and 24 meet at the top line, then 1, 2, 3 ... clockwise (one hour per wedge).
 * Every block of the day (sleep, meals, classes, study tasks, free time) is a coloured arc and every one of them can be
 * touched. Study tasks can be dragged or stretched from both ends; sleep, bath, meals and free time can be stretched
 * from the end handle; classes, travel and calendar blocks open their details.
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
// The < > handles live in the empty gap between the hub and the block ring, so they never sit on a task, an hour number or a tick mark.
const R_KNOB = (R_HUB + 2 + R_BLOCK_IN) / 2 // 107
const KNOB_R = 9.5
const KNOB_SEP = ((2 * (KNOB_R + 1.1) + 2) / R_KNOB) * (180 / Math.PI) // smallest angle between two knobs so they never touch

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
// The same skill / subject must always have the same colour, even when it is saved as several tasks (planner + class break).
const normTitle = (t) => String(t || '').replace(/\(cont\.\)|\(part \d+\)/gi, '').trim().toLowerCase()
export function titleColor(title) {
  let h = 0
  for (const ch of normTitle(title)) h = (h * 31 + ch.charCodeAt(0)) >>> 0
  return TASK_PALETTE[h % TASK_PALETTE.length]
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
  if (b.task_id) return titleColor(b.title || b.label)
  if (isExtraFree(b)) return '#2dd4bf' // free time the student added
  if (b.filler && b.fill_kind !== 'break' && b.title) return lighten(titleColor(b.title), 0.45)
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
  if (b.filler) return { start: true, end: true } // suggested study, skill and break slots can all be stretched or shrunk from both ends
  const t = String(b.title || '')
  if (b.layer === 'L2_routine') return ROUTINE_TITLES.includes(t) || t === 'Free time' ? { start: true, end: true } : null
  if (b.layer === 'L2_latenight') return { start: false, end: true }
  if (b.layer === 'L3_travel' || b.layer === 'L4_classes' || b.layer === 'L6_life') return { start: true, end: true }
  if (b.layer === 'L5_calendar') return b.non_blocking || /^holiday/i.test(t) ? null : { start: true, end: true } // an exam or test of the calendar
  if (b.layer === 'L1_sleep') {
    if (t.startsWith('Sleep (morning)')) return { start: false, end: true } // the end is the wake-up time
    if (t.startsWith('Sleep (night)')) return b.end_min >= 1440 ? { start: true, end: false } : { start: true, end: true } // the start is bedtime
  }
  return null
}

// limits the server accepts for sleep and the late-night stretch (wake-up 02:00-12:00, bedtime 16:00-24:00 ...)
function boundsOf(b) {
  const t = String(b.title || '')
  let sB = [0, 1440]
  let eB = [0, 1440]
  if (t.startsWith('Sleep (morning)')) eB = [120, 720]
  else if (t.startsWith('Sleep (night)')) {
    if (b.end_min >= 1440) sB = [960, 1435]
    else { sB = [0, 235]; eB = [120, 720] }
  } else if (b.layer === 'L2_latenight') eB = [5, 239]
  return { sB, eB }
}

// the part of a new window [s, e] that lies outside the block's own span: the time it newly takes from its neighbours
const claim = (s, e, own) => {
  const out = []
  if (s < own[0]) out.push([s, Math.min(e, own[0])])
  if (e > own[1]) out.push([Math.max(s, own[1]), e])
  return out
}

export function stretchOf() {
  // sleep, meals and free time no longer exist on the wheel: only the student's own tasks (and the timetable) are drawn
  return null
}

export function DayWheel({ timeline, selected, onSelect, onMove, onExtend, onStretch, onRoutineResize, onPreview, onPieces, onEmptyClick, nowMin: serverNow }) {
  // live clock: the part of today that is already over is shaded
  const [clock, setClock] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setClock(new Date()), 15000)
    return () => clearInterval(t)
  }, [])
  const isToday = timeline.date === `${clock.getFullYear()}-${String(clock.getMonth() + 1).padStart(2, '0')}-${String(clock.getDate()).padStart(2, '0')}`
  const nowMin = isToday ? clock.getHours() * 60 + clock.getMinutes() : serverNow
  const dayIso = `${clock.getFullYear()}-${String(clock.getMonth() + 1).padStart(2, '0')}-${String(clock.getDate()).padStart(2, '0')}`
  const isPast = timeline.date < dayIso // a day that is over: shown dark and view-only
  const lockMin = isPast ? 1440 : isToday ? nowMin : 0 // nothing before this minute can be changed
  const svgRef = useRef(null)
  const [drag, setDrag] = useState(null) // { id, s, e, mode } for study tasks
  const [stretch, setStretch] = useState(null) // { key, s, e, delta } preview for sleep / routine / free time
  const [tip, setTip] = useState(null) // { x, y, data } hover card
  const dragRef = useRef(null)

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

  // Where the two knobs sit. Normally right under the edge they control; a very short task would make them touch,
  // so they fan out sideways (a thin leader line still joins each knob to its edge).
  const knobDegs = (sM, eM) => {
    const ds = minToDeg(((sM % 1440) + 1440) % 1440)
    const de = minToDeg(((eM % 1440) + 1440) % 1440)
    const dd = (((de - ds) % 360) + 360) % 360
    if (eM - sM > 720 || dd >= KNOB_SEP) return { start: ds, end: de }
    const mid = ds + dd / 2
    return { start: (mid - KNOB_SEP / 2 + 360) % 360, end: (mid + KNOB_SEP / 2) % 360 }
  }

  // Any block can push into its neighbours: they shrink (keeping at least MIN_DUR) instead of acting as a wall. Study tasks are not
  // listed here because the planner moves them by itself. Returns the [block, newStart, newEnd] changes, or null if it cannot be done.
  const trimsFor = (regions, self, taskId) => {
    const out = []
    for (const x of blocks) {
      if (x === self || !HARD.has(x.layer) || x.non_blocking) continue
      if (taskId && x.task_id === taskId) continue
      if (x.title === 'Wake up' || (x.layer === 'L5_calendar' && /^holiday/i.test(x.title || ''))) continue
      for (const [rs, re] of regions) {
        if (re <= x.start_min || rs >= x.end_min) continue
        const ed = routineEditOf(x)
        if (!ed) return null
        const bd = boundsOf(x)
        if (rs <= x.start_min && re >= x.end_min) return null // would swallow it whole
        if (rs <= x.start_min) {
          if (!ed.start || x.end_min - re < MIN_DUR || re < bd.sB[0] || re > bd.sB[1]) return null
          out.push([x, re, x.end_min])
        } else if (re >= x.end_min) {
          if (!ed.end || rs - x.start_min < MIN_DUR || rs < bd.eB[0] || rs > bd.eB[1]) return null
          out.push([x, x.start_min, rs])
        } else return null // right in the middle of it: would cut it in two
      }
    }
    return out
  }
  const gaveWay = (trims) => (trims.length ? `${trims.map((t) => t[0].title).join(', ')} gives way` : '')

  const beginDrag = (e, b, mode, piece = false) => {
    if (!b.task_id) return
    e.stopPropagation()
    const whole = spans[b.task_id] || { s: b.start_min, e: b.end_min }
    if (whole.e <= lockMin || (mode !== 'end' && whole.s < lockMin)) {
      onSelect({ kind: 'task', id: b.task_id })
      return
    }
    if (b.task_status === 'done') {
      onSelect({ kind: 'task', id: b.task_id }) // a finished task can be opened, just not moved
      return
    }
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    const sp = spans[b.task_id]
    const isSplit = (sp?.n || 1) > 1
    const mine = blocks.filter((x) => x.task_id === b.task_id).sort((x, y) => x.start_min - y.start_min)
    let ts
    let te
    let own
    let lo = 0
    let hi = 1440
    if (piece) {
      // one piece of a split task: it can grow until the next piece of the same task, and takes time from the blocks around it
      ts = b.start_min
      te = b.end_min
      own = [ts, te]
      const i = mine.indexOf(b)
      lo = i > 0 ? mine[i - 1].end_min : 0
      hi = i < mine.length - 1 ? mine[i + 1].start_min : 1440
    } else {
      ts = sp ? sp.s : b.start_min
      te = isSplit && mode === 'move' ? sp.s + sp.mins : (sp ? sp.e : b.end_min)
      own = [sp ? sp.s : ts, sp ? sp.e : te]
      // an end that reaches midnight can carry on into tomorrow up to its late bedtime
      const lateNext = Number(timeline?.next_day_late_bedtime_min || 0)
      if (mode === 'end' && lateNext > 0) hi = 1440 + lateNext
    }
    dragRef.current = {
      lo, hi, own, selfBlk: b,
      piece: piece ? { b, mine } : null,
      isSplit: isSplit && mode !== 'move' && !piece,
      id: b.task_id, mode, s0: ts, e0: te,
      m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY,
    }
    setDrag({ id: b.task_id, s: ts, e: te, mode, piece: piece ? b.start_min : null })
  }

  // drag either end of sleep / bath / meals / free time / travel / classes / exams / suggested slots
  const beginRoutine = (e, b, mode) => {
    if (b.end_min <= lockMin || (mode !== 'end' && b.start_min < lockMin)) return
    const ed = routineEditOf(b)
    if (!ed) return
    e.stopPropagation()
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    let lo = 0
    let hi = 1440
    if (b.filler) {
      // a suggested slot becomes a task, so it stops at the study tasks around it; fixed blocks give way instead
      for (const x of blocks) {
        if (x === b || x.filler || !x.layer.startsWith('L7_study')) continue
        if (x.end_min <= b.start_min && x.end_min > lo) lo = x.end_min
        if (x.start_min >= b.end_min && x.start_min < hi) hi = x.start_min
      }
    }
    const { sB, eB } = boundsOf(b)
    dragRef.current = { routine: true, b, mode, lo, hi, sB, eB, s0: b.start_min, e0: b.end_min, m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY, cur: null }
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
      let trims = []
      if (d.mode === 'start') {
        let cand = Math.max(d.lo, d.sB[0], Math.min(d.e0 - MIN_DUR, d.sB[1], snap(d.s0 + diff)))
        while (cand < d.s0) {
          const t = trimsFor([[cand, d.s0]], d.b, null)
          if (t) { trims = t; break }
          cand = Math.min(cand + SNAP, d.s0)
        }
        s0 = cand
      } else {
        let cand = Math.min(d.hi, d.eB[1], Math.max(d.s0 + MIN_DUR, d.eB[0], snap(d.e0 + diff)))
        while (cand > d.e0) {
          const t = trimsFor([[d.e0, cand]], d.b, null)
          if (t) { trims = t; break }
          cand = Math.max(cand - SNAP, d.e0)
        }
        en = cand
      }
      d.cur = { s: s0, e: en, trims }
      setStretch({ key: blockKey(d.b), s: s0, e: en, delta: 0 })
      return
    }

    let s = d.s0
    let en = d.e0
    let trims = []
    if (d.mode === 'start') {
      let cand = Math.max(d.lo, Math.min(d.e0 - MIN_DUR, snap(d.s0 + diff)))
      while (cand < d.s0) {
        const t = trimsFor(claim(cand, d.e0, d.own), d.selfBlk, d.id)
        if (t) { trims = t; break }
        cand = Math.min(cand + SNAP, d.s0)
      }
      s = cand
    } else if (d.mode === 'end') {
      let cand = Math.min(d.hi, Math.max(d.s0 + MIN_DUR, snap(d.e0 + diff)))
      while (cand > d.e0) {
        const t = trimsFor(claim(d.s0, cand, d.own), d.selfBlk, d.id)
        if (t) { trims = t; break }
        cand = Math.max(cand - SNAP, d.e0)
      }
      en = cand
    } else {
      // moving the whole task: it can land on routine blocks, classes and exams, which give way around it
      const dur = d.e0 - d.s0
      let cand = Math.max(0, Math.min(1440 - dur, snap(d.s0 + diff)))
      while (cand !== d.s0) {
        const t = trimsFor(claim(cand, cand + dur, d.own), d.selfBlk, d.id)
        if (t) { trims = t; break }
        cand = cand > d.s0 ? Math.max(cand - SNAP, d.s0) : Math.min(cand + SNAP, d.s0)
      }
      s = cand
      en = cand + dur
    }
    d.cur = { s, e: en, trims }
    setDrag({ id: d.id, s, e: en, mode: d.mode, piece: d.piece ? d.piece.b.start_min : null, limited: gaveWay(trims) })
  }

  const onPointerUp = () => {
    const d = dragRef.current
    dragRef.current = null
    if (!d) return
    if (d.routine) {
      setStretch(null)
      const cur = d.cur
      if (d.moved && cur && (cur.s !== d.s0 || cur.e !== d.e0)) {
        for (const [x, ns, ne] of cur.trims || []) onPreview?.(x, ns, ne)
        onPreview?.(d.b, cur.s, cur.e)
        const apply = async () => {
          for (const [x, ns, ne] of cur.trims || []) await onRoutineResize?.(x, ns, ne, true)
          await onRoutineResize?.(d.b, cur.s, cur.e)
        }
        apply()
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
      for (const [x, ns, ne] of cur.trims || []) onPreview?.(x, ns, ne)
      if (!d.piece && !d.isSplit) onPreview?.(d.selfBlk, cur.s, cur.e)
      const apply = async () => {
        // neighbours that gave way shrink first, then the task itself is changed
        for (const [x, ns, ne] of cur.trims || []) await onRoutineResize?.(x, ns, ne, true)
        if (d.piece) {
          const pieces = d.piece.mine.map((p) => (p === d.piece.b ? { start_min: cur.s, end_min: cur.e } : { start_min: p.start_min, end_min: p.end_min }))
          await onPieces?.(d.id, pieces)
        } else if (d.isSplit && onExtend) {
          const delta = d.mode === 'start' ? (d.s0 - cur.s) : (cur.e - d.e0)
          if (Math.abs(delta) >= 5) await onExtend(d.id, delta, d.mode)
        } else {
          await onMove(d.id, cur.s, cur.e)
        }
      }
      apply()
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
            : { a: timeline.weekday.slice(0, 3), b: isPast ? 'view only' : timeline.date.slice(5) }

  const labelFor = (b, a0, a1, rIn, rOut, small) => {
    const dur = b.end_min - b.start_min
    const rm = (rIn + rOut) / 2
    const thick = (dur / 1440) * 2 * Math.PI * rm // width of the arc, where the letters stack sideways
    const fs = small ? 9.5 : thick >= 44 ? 13 : thick >= 30 ? 11.5 : thick >= 16 ? 10 : 8
    if (thick < fs + 2) return null // too narrow: the hover card still shows it
    const mid = (a0 + a1) / 2
    const [tx, ty] = pt(rm, mid)
    const flip = mid >= 180
    const rotate = flip ? mid + 90 : mid - 90
    const maxChars = Math.floor((rOut - rIn - 12) / (fs * 0.6))
    if (maxChars < 2) return null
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

  const renderBlock = (b, i) => {
    const isDragged = drag && drag.id === b.task_id && (drag.piece == null || drag.piece === b.start_min) && !(drag.mode === 'end' && drag.piece == null && b.end_min !== spans[b.task_id]?.e)
    if (isDragged && spans[b.task_id]?.n > 1 && drag.mode === 'move' && b.start_min !== spans[b.task_id].s) return null
    const isStretched = stretch && stretch.key === blockKey(b) && b.key0 == null
    const s = isDragged ? (drag.mode === 'end' && spans[b.task_id]?.n > 1 ? b.start_min : drag.s) : isStretched ? stretch.s : b.start_min
    const rawE = isDragged ? (drag.mode === 'start' && spans[b.task_id]?.n > 1 ? b.end_min : drag.e) : isStretched ? stretch.e : b.end_min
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
  const handleBlock = drag && drag.piece != null ? null : drag ? { s: drag.s, e: drag.e, b: blocks.find((x) => x.task_id === drag.id) } : selBlock && selBlock.task_status !== 'done' ? { s: spans[selBlock.task_id]?.s ?? selBlock.start_min, e: spans[selBlock.task_id]?.e ?? selBlock.end_min, b: selBlock } : null

  const handle = (key, mode, m, onDown, label, color, knobDeg) => {
    const deg = minToDeg(((m % 1440) + 1440) % 1440)
    const kd = knobDeg ?? deg
    const c = color || 'var(--ink)'
    const [kx, ky] = pt(R_KNOB, kd)
    const [ox, oy] = pt(R_BLOCK, deg) // outer end of the edge line: stops at the block ring, never touches the hour ring
    const [ix, iy] = pt(R_BLOCK_IN, deg)
    const trail = `M${ox} ${oy} L${ix} ${iy} L${kx} ${ky}`
    return (
      <g key={key} style={{ cursor: 'ew-resize', touchAction: 'none' }} onPointerDown={onDown}>
        <path d={trail} fill="none" stroke="transparent" strokeWidth="8" strokeLinecap="round" strokeLinejoin="round" />
        <path d={trail} fill="none" stroke="#ffffff" strokeWidth="4" strokeLinecap="round" strokeLinejoin="round" />
        <path d={trail} fill="none" stroke={c} strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx={kx} cy={ky} r={KNOB_R + 1.5} fill="transparent" />
        <circle cx={kx} cy={ky} r={KNOB_R} fill="#ffffff" stroke={c} strokeWidth="2.2" />
        <path d={mode === 'start' ? 'M1.8 -4 L-2.4 0 L1.8 4' : 'M-1.8 -4 L2.4 0 L-1.8 4'} transform={`translate(${kx} ${ky}) rotate(${kd})`} fill="none" stroke={c} strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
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
            style={{ cursor: onEmptyClick && !isPast ? 'copy' : 'default' }}
            onClick={(ev) => onEmptyClick && !isPast && onEmptyClick(Math.min(1435, Math.floor(snap(minuteAt(ev.clientX, ev.clientY)) / SNAP) * SNAP))}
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
                    <text x={x} y={y - 7} textAnchor="middle" dominantBaseline="central" fontSize="12" fontWeight="800" fill="var(--ink)">0</text>
                    <text x={x} y={y + 5} textAnchor="middle" dominantBaseline="central" fontSize="9" fontWeight="600" fill="var(--mut)">24</text>
                  </>
                ) : (
                  <text x={x} y={y + 0.5} textAnchor="middle" dominantBaseline="central" fontSize="13" fontWeight={h % 6 === 0 ? 800 : 600} fill={h % 6 === 0 ? 'var(--ink)' : 'var(--mut)'}>{h}</text>
                )}
              </g>
            )
          })}

          {/* NOW needle */}
          {isToday && nowMin > 0 && <path data-past d={arcPath(0, minToDeg(nowMin), R_BLOCK, R_BLOCK_IN)} fill="#000" opacity="0.55" pointerEvents="none" />}
          {isPast && <path data-past d={arcPath(0, 359.99, R_BLOCK, R_BLOCK_IN)} fill="#000" opacity="0.62" pointerEvents="none" />}

          {nowMin != null && (
            <g style={{ pointerEvents: 'none' }}>
              <line x1={pt(R_BLOCK_IN, minToDeg(nowMin))[0]} y1={pt(R_BLOCK_IN, minToDeg(nowMin))[1]} x2={pt(R_BLOCK - 6, minToDeg(nowMin))[0]} y2={pt(R_BLOCK - 6, minToDeg(nowMin))[1]} stroke="#e0556f" strokeWidth="2" strokeLinecap="butt" />
              <circle cx={pt(R_BLOCK - 7, minToDeg(nowMin))[0]} cy={pt(R_BLOCK - 7, minToDeg(nowMin))[1]} r="5" fill="#e0556f" stroke="#fff" strokeWidth="1.5" />
            </g>
          )}

          {drag && drag.piece != null && (
            <g style={{ pointerEvents: 'none' }}>{handle('piece', drag.mode, drag.mode === 'start' ? drag.s : drag.e, () => { }, '', '#111827')}</g>
          )}

          {/* the big < > handles show on the block you select */}
          {handleBlock && handleBlock.b && (() => {
            const kd = knobDegs(handleBlock.s, handleBlock.e)
            return [['start', handleBlock.s], ['end', handleBlock.e]].map(([mode, m]) =>
              (mode === 'end' ? handleBlock.e > lockMin : handleBlock.s >= lockMin) && handle(mode, mode, m, (ev) => beginDrag(ev, handleBlock.b, mode), mode === 'start' ? 'Drag to change the start time' : 'Drag to change the end time', blockColor(handleBlock.b), kd[mode]),
            )
          })()}

          {/* same for a routine block (sleep, bath, meals, free time): handles only while it is selected */}
          {!handleBlock && selRoutine && (() => {
            const ed = routineEditOf(selRoutine)
            const live = stretch && stretch.key === blockKey(selRoutine)
            const sM = live ? stretch.s : selRoutine.start_min
            const eM = live ? stretch.e : selRoutine.end_min
            const kd = knobDegs(sM, eM)
            return [['start', sM], ['end', eM]]
              .filter(([mode]) => ed[mode] && (mode === 'end' ? eM > lockMin : sM >= lockMin))
              .map(([mode, m]) => handle(`rt-${mode}`, mode, m, (ev) => beginRoutine(ev, selRoutine, mode), mode === 'start' ? 'Drag to change the start time' : 'Drag to change the end time', blockColor(selRoutine), kd[mode]))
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