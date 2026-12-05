import { Icon } from '../ui'
import { useMemo, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

/**
 * 24-hour spin wheel for one day. 0 and 24 meet at the top line, then 1, 2, 3 ... clockwise (one hour per wedge).
 * Every block of the day (sleep, meals, classes, study tasks, free time) is drawn as a coloured arc with its name.
 * Study tasks can be dragged (move) or stretched from either end (resize); the plan reflows around them.
 */

const CX = 300
const CY = 300
const R_RIM = 292
const R_RIM_IN = 266
const R_HOUR = 262
const R_HOUR_IN = 224
const R_BLOCK = 220
const R_BLOCK_IN = 112
const R_HUB = 84
const SNAP = 5 // minutes

const WEDGE = ['#ff3d8b', '#ffd23f', '#7ed321', '#14b8c9', '#2f7ff0', '#9b59f0']

export const WHEEL_COLORS = {
  L0_free: '#ffffff',
  L1_sleep: '#aab8f5',
  L2_latenight: '#c9b8f5',
  L2_routine: '#ffd28a',
  L3_travel: '#9fb0d8',
  L4_classes: '#8b5cf6',
  L5_calendar: '#ff4d7e',
  L6_life: '#ff4d7e',
  L7_study_academic: '#2f6bff',
  L7_study_career: '#ff8a1f',
  L7_study_learning: '#00b37e',
  L7_buffer: '#ffe27a',
}
// Every study task gets its own colour (stable per task id), so no two tasks look alike.
export const TASK_PALETTE = [
  '#2563eb', '#d97706', '#059669', '#7c3aed', '#db2777', '#0891b2',
  '#dc2626', '#4d7c0f', '#4f46e5', '#c2410c', '#0d9488', '#9333ea',
  '#be123c', '#0369a1', '#a16207', '#15803d',
]
export function taskColor(id) {
  const n = Math.abs(Number(id) || 0)
  return TASK_PALETTE[n % TASK_PALETTE.length]
}
// readable text colour for any fill
export function textOn(hex) {
  const h = hex.replace('#', '')
  const [r, g, b] = [0, 2, 4].map((i) => parseInt(h.slice(i, i + 2), 16))
  return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.62 ? '#1b2559' : '#ffffff'
}
// darker shade used for the task boundary
export function shade(hex, f = 0.62) {
  const h = hex.replace('#', '')
  return '#' + [0, 2, 4].map((i) => Math.round(parseInt(h.slice(i, i + 2), 16) * f).toString(16).padStart(2, '0')).join('')
}
export const isExtraFree = (b) => b.layer === 'L6_life' && /^free time/i.test(b.title || '')
export function blockColor(b) {
  if (b.task_id) return taskColor(b.task_id)
  if (isExtraFree(b)) return '#7fe0c9' // free time the student added
  return WHEEL_COLORS[b.layer] || '#9aa3d6'
}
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
        background: '#fff', color: '#0e1a4f', border: '2px solid #0e1a4f', borderLeft: `8px solid ${tip.color}`,
        borderRadius: 14, padding: '10px 12px', boxShadow: '0 12px 28px rgba(14,26,79,.28)', display: 'grid', gap: 4,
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
          {tip.note && <span style={{ fontSize: 11, fontWeight: 700, opacity: 0.65, alignSelf: 'center' }}>{tip.note}</span>}
        </div>
      )}
    </div>,
    document.body,
  )
}

const HARD = new Set(['L3_travel', 'L4_classes', 'L5_calendar', 'L6_life'])
const MIN_DUR = 5

const clip = (s, n) => (s.length > n ? `${s.slice(0, Math.max(1, n - 1))}…` : s)

export function DayWheel({ timeline, selected, onSelect, onMove, nowMin }) {
  const svgRef = useRef(null)
  const [rot, setRot] = useState(0)
  const [spinning, setSpinning] = useState(false)
  const [animate, setAnimate] = useState(false)
  const [drag, setDrag] = useState(null) // { id, s, e, mode }
  const [tip, setTip] = useState(null) // { x, y, data } hover card
  const dragRef = useRef(null)

  const blocks = useMemo(
    () => [...timeline.blocks].filter((b) => b.end_min > b.start_min).sort((a, b) => ORDER(a.layer) - ORDER(b.layer) || a.start_min - b.start_min),
    [timeline],
  )

  const selBlock = selected?.kind === 'task' ? blocks.find((b) => b.task_id === selected.id) : null

  // ---- pointer -> minutes of the day (undo the wheel's rotation) ----
  const minuteAt = (clientX, clientY) => {
    const r = svgRef.current.getBoundingClientRect()
    const dx = clientX - (r.left + r.width / 2)
    const dy = clientY - (r.top + r.height / 2)
    let deg = (Math.atan2(dx, -dy) * 180) / Math.PI - rot
    deg = ((deg % 360) + 360) % 360
    return (deg / 360) * 1440
  }
  const snap = (m) => Math.round(m / SNAP) * SNAP

  const beginDrag = (e, b, mode) => {
    if (spinning || !b.task_id || b.task_status === 'done') return
    e.stopPropagation()
    setTip(null)
    e.currentTarget.setPointerCapture?.(e.pointerId)
    // the free gap around this task: it cannot cross a class, travel, calendar event or busy block
    let lo = 0
    let hi = 1440
    let loName = ''
    let hiName = ''
    for (const x of blocks) {
      if (!HARD.has(x.layer) || x.task_id === b.task_id) continue
      if (x.end_min <= b.start_min && x.end_min > lo) { lo = x.end_min; loName = x.title }
      if (x.start_min >= b.end_min && x.start_min < hi) { hi = x.start_min; hiName = x.title }
    }
    dragRef.current = {
      lo, hi, loName, hiName,
      id: b.task_id, mode, s0: b.start_min, e0: b.end_min,
      m0: minuteAt(e.clientX, e.clientY), moved: false, x: e.clientX, y: e.clientY,
    }
    setDrag({ id: b.task_id, s: b.start_min, e: b.end_min, mode })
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
    const cur = d.cur
    setDrag(null)
    if (!d.moved) {
      onSelect({ kind: 'task', id: d.id })
      return
    }
    if (cur && (cur.s !== d.s0 || cur.e !== d.e0)) onMove(d.id, cur.s, cur.e)
  }

  // ---- spin ----
  const spinTo = (targetMin) => {
    if (spinning) return
    setSpinning(true)
    setAnimate(true)
    // bring that time under the pointer at the top, after a few full turns
    const target = -minToDeg(targetMin) - 360 * 3
    setRot(target)
    setTimeout(() => {
      setAnimate(false)
      setRot(-minToDeg(targetMin))
      setSpinning(false)
    }, 3200)
  }
  const resetWheel = () => {
    setAnimate(true)
    setRot(0)
    setTimeout(() => setAnimate(false), 700)
  }

  const hubTitle = drag
    ? { a: `${hhmm(drag.s)} – ${hhmm(drag.e)}`, b: drag.limited ? clip(drag.limited, 16) : fmtDur(drag.e - drag.s) }
    : selected?.kind === 'task' && selBlock
      ? { a: `${selBlock.start_hhmm} – ${selBlock.end_hhmm}`, b: fmtDur(selBlock.duration_min) }
      : nowMin != null
        ? { a: hhmm(nowMin), b: 'now' }
        : { a: timeline.weekday.slice(0, 3), b: timeline.date.slice(5) }

  const labelFor = (b, a0, a1) => {
    const dur = b.end_min - b.start_min
    if (dur < 35) return null
    const mid = (a0 + a1) / 2
    const [tx, ty] = pt((R_BLOCK + R_BLOCK_IN) / 2 + 6, mid)
    const flip = mid >= 180
    const rotate = flip ? mid + 90 : mid - 90
    const maxChars = Math.floor((R_BLOCK - R_BLOCK_IN - 10) / 6.4)
    const thick = (dur / 1440) * 2 * Math.PI * 165
    const fs = thick >= 44 ? 13 : thick >= 30 ? 12 : 10.5
    return (
      <text
        x={tx}
        y={ty}
        transform={`rotate(${rotate} ${tx} ${ty})`}
        textAnchor="middle"
        dominantBaseline="central"
        fontSize={fs}
        fontWeight="800"
        fill={textOn(blockColor(b))}
        style={{ pointerEvents: 'none' }}
      >
        {clip(b.title.replace(/\(cont\.\)/, '↪'), maxChars)}
      </text>
    )
  }

  const renderBlock = (b, i) => {
    const isDragged = drag && drag.id === b.task_id
    const s = isDragged ? drag.s : b.start_min
    const e = isDragged ? drag.e : b.end_min
    const a0 = minToDeg(s)
    const a1 = minToDeg(e)
    const color = blockColor(b)
    const isSel = selected?.kind === 'task' && selected.id === b.task_id
    const isFreeSel = selected?.kind === 'free' && selected.start === b.start_min
    const task = !!b.task_id
    const done = b.task_status === 'done'
    const clickable = task || b.layer === 'L0_free'
    return (
      <g key={`${i}-${b.start_min}-${b.layer}`}>
        <path
          d={arcPath(a0, a1, R_BLOCK_IN, R_BLOCK)}
          fill={color}
          fillOpacity={done ? 0.45 : b.layer === 'L0_free' ? 0.55 : 1}
          stroke={isSel || isFreeSel ? '#0e1a4f' : shade(color)}
          strokeWidth={isSel || isFreeSel ? 4 : 2.5}
          strokeLinejoin="round"
          style={{ cursor: !clickable ? 'default' : task && !done ? (isSel ? 'grab' : 'pointer') : 'pointer', touchAction: 'none' }}
          onPointerDown={task ? (ev) => beginDrag(ev, b, 'move') : undefined}
          onPointerEnter={(ev) => ev.pointerType === 'mouse' && setTip({ x: ev.clientX, y: ev.clientY, data: tipOf(b) })}
          onPointerMove={(ev) => ev.pointerType === 'mouse' && setTip((t) => (t ? { ...t, x: ev.clientX, y: ev.clientY } : { x: ev.clientX, y: ev.clientY, data: tipOf(b) }))}
          onPointerLeave={() => setTip(null)}
          onClick={!task && b.layer === 'L0_free' ? () => onSelect({ kind: 'free', start: b.start_min, end: b.end_min }) : !task ? () => onSelect({ kind: 'info', block: b }) : undefined}
        >
        </path>
        {labelFor({ ...b, start_min: s, end_min: e }, a0, a1)}
        {task && b.fixed && !isDragged && (
          <circle cx={pt(R_BLOCK - 7, (a0 + a1) / 2)[0]} cy={pt(R_BLOCK - 7, (a0 + a1) / 2)[1]} r="3.2" fill="#fff" stroke="#0e1a4f" strokeWidth="1.5" style={{ pointerEvents: 'none' }} />
        )}
      </g>
    )
  }

  // handles on the selected (or dragged) task
  const handleBlock = drag ? { s: drag.s, e: drag.e, b: blocks.find((x) => x.task_id === drag.id) } : selBlock && selBlock.task_status !== 'done' ? { s: selBlock.start_min, e: selBlock.end_min, b: selBlock } : null

  return (
    <div style={{ position: 'relative', margin: '0 auto', width: '100%', maxWidth: 600 }}>
      <svg
        ref={svgRef}
        viewBox="0 0 600 600"
        style={{ display: 'block', width: '100%', height: 'auto', userSelect: 'none', touchAction: 'none', filter: 'drop-shadow(0 10px 18px rgba(14,26,79,.25))' }}
        role="img"
        aria-label="24 hour day wheel"
        onPointerMove={onPointerMove}
        onPointerUp={onPointerUp}
        onPointerCancel={onPointerUp}
      >
        <defs>
          <radialGradient id="hubg" cx="35%" cy="30%" r="80%">
            <stop offset="0%" stopColor="#ff7ab5" />
            <stop offset="100%" stopColor="#e0006f" />
          </radialGradient>
          <linearGradient id="rimg" x1="0" y1="0" x2="1" y2="1">
            <stop offset="0%" stopColor="#3ec9f2" />
            <stop offset="100%" stopColor="#1b7fd0" />
          </linearGradient>
        </defs>

        <g style={{ transform: `rotate(${rot}deg)`, transformOrigin: `${CX}px ${CY}px`, transition: animate ? 'transform 3.1s cubic-bezier(.12,.72,.12,1)' : 'none' }}>
          {/* rim */}
          <circle cx={CX} cy={CY} r={(R_RIM + R_RIM_IN) / 2} fill="none" stroke="url(#rimg)" strokeWidth={R_RIM - R_RIM_IN} />
          {Array.from({ length: 48 }).map((_, i) => {
            const [x, y] = pt((R_RIM + R_RIM_IN) / 2, i * 7.5)
            return <circle key={i} cx={x} cy={y} r="2.6" fill="#ffd23f" />
          })}

          {/* 24 hour wedges */}
          {Array.from({ length: 24 }).map((_, h) => (
            <path key={h} d={arcPath(h * 15, (h + 1) * 15, R_HOUR_IN, R_HOUR)} fill={WEDGE[h % WEDGE.length]} stroke={WEDGE[h % WEDGE.length]} strokeWidth="0.8" />
          ))}

          {/* block ring base */}
          <circle cx={CX} cy={CY} r={(R_BLOCK + R_BLOCK_IN) / 2} fill="none" stroke="#f1f4ff" strokeWidth={R_BLOCK - R_BLOCK_IN} />

          {blocks.map(renderBlock)}

          {/* hour numbers sit on the hour lines: 0/24 at the top line, then 1, 2, 3 ... */}
          {Array.from({ length: 24 }).map((_, h) => {
            const [x, y] = pt((R_HOUR + R_HOUR_IN) / 2, h * 15)
            return (
              <g key={h} style={{ pointerEvents: 'none' }}>
                <circle cx={x} cy={y} r={h === 0 ? 17 : 12.5} fill="#fff" stroke="#0e1a4f" strokeWidth="1.6" />
                {h === 0 ? (
                  <>
                    <text x={x} y={y - 3.5} textAnchor="middle" dominantBaseline="central" fontSize="10" fontWeight="900" fill="#0e1a4f">0</text>
                    <text x={x} y={y + 7} textAnchor="middle" dominantBaseline="central" fontSize="8.5" fontWeight="900" fill="#e0006f">24</text>
                  </>
                ) : (
                  <text x={x} y={y + 0.5} textAnchor="middle" dominantBaseline="central" fontSize="12" fontWeight="900" fill="#0e1a4f">{h}</text>
                )}
              </g>
            )
          })}

          {/* NOW needle */}
          {nowMin != null && (
            <g style={{ pointerEvents: 'none' }}>
              <line x1={pt(R_HUB, minToDeg(nowMin))[0]} y1={pt(R_HUB, minToDeg(nowMin))[1]} x2={pt(R_HOUR, minToDeg(nowMin))[0]} y2={pt(R_HOUR, minToDeg(nowMin))[1]} stroke="#0e1a4f" strokeWidth="3.5" strokeLinecap="round" />
              <circle cx={pt(R_BLOCK + 2, minToDeg(nowMin))[0]} cy={pt(R_BLOCK + 2, minToDeg(nowMin))[1]} r="6" fill="#ff1f5a" stroke="#fff" strokeWidth="2" />
            </g>
          )}

          {/* resize handles */}
          {handleBlock && !spinning && (
            <>
              {[['start', handleBlock.s], ['end', handleBlock.e]].map(([mode, m]) => {
                const [x, y] = pt(mode === 'start' ? R_BLOCK - 18 : R_BLOCK_IN + 18, minToDeg(m))
                return (
                  <g key={mode} style={{ cursor: 'grab', touchAction: 'none' }} onPointerDown={(ev) => beginDrag(ev, handleBlock.b, mode)}>
                    <circle cx={x} cy={y} r="24" fill="transparent" />
                    <circle cx={x} cy={y} r="14" fill="#fff" stroke="#0e1a4f" strokeWidth="3.5" />
                    <path d={mode === 'start' ? 'M-3 -5 L-8 0 L-3 5' : 'M3 -5 L8 0 L3 5'} transform={`translate(${x} ${y}) rotate(${minToDeg(m)})`} fill="none" stroke="#e0006f" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
                    <title>{mode === 'start' ? 'Drag to change the start time' : 'Drag to change the end time'}</title>
                  </g>
                )
              })}
            </>
          )}
        </g>

        {/* hub */}
        <circle cx={CX} cy={CY} r={R_HUB + 6} fill="#fff" />
        <circle cx={CX} cy={CY} r={R_HUB} fill="url(#hubg)" stroke="#fff" strokeWidth="4" />
        <text x={CX} y={CY - 8} textAnchor="middle" dominantBaseline="central" fontSize="24" fontWeight="900" fill="#fff">{hubTitle.a}</text>
        <text x={CX} y={CY + 20} textAnchor="middle" dominantBaseline="central" fontSize="14" fontWeight="800" fill="#ffe5f1">{hubTitle.b}</text>
      </svg>

      {tip && !drag && !spinning && <TipCard tip={tip.data} x={tip.x} y={tip.y} />}

      <div className="flex flex-wrap justify-center gap-2 mt-3">
        {nowMin != null && (
          <button type="button" className="btn s" disabled={spinning} onClick={() => spinTo(nowMin)}>
            <Icon name="clock" /> {spinning ? 'Spinning...' : 'Spin to now'}
          </button>
        )}
        <button type="button" className="btn s g" disabled={spinning} onClick={resetWheel}>
          ⟲ 0 / 24 on top
        </button>
      </div>
    </div>
  )
}
