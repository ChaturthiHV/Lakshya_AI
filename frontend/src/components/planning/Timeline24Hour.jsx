import { useEffect, useMemo, useRef, useState } from 'react'
import { format } from 'date-fns'
import Button from '../ui/Button'
import Modal from '../ui/Modal'
import Field from '../ui/Field'

const ROW = 60 // px per hour
const hh = (h) => `${String(h).padStart(2, '0')}:00`

const STYLE = {
  class: 'border-l-4 border-l-lk-blue border-brand-100 bg-brand-100/70 text-navy',
  lab: 'border-l-4 border-l-violet-500 border-violet-100 bg-violet-50 text-violet-950',
  learning: 'border-l-4 border-l-emerald-500 border-emerald-200 bg-emerald-50 text-emerald-950',
  busy: 'border-l-4 border-l-amber-500 border-amber-200 bg-amber-50 text-amber-950',
  sleep: 'border-slate-100 bg-[repeating-linear-gradient(135deg,#f8fafc,#f8fafc_8px,#f1f5f9_8px,#f1f5f9_16px)] text-slate-500',
}
const TAG = { class: 'Class', lab: 'Lab', learning: 'AI study', busy: 'Busy', sleep: 'Rest' }
const MERGE = new Set(['class', 'lab', 'sleep', 'busy'])

// The API returns 24 one-hour rows. Join consecutive rows of the same class / lab / rest into one block.
function toBlocks(timeline) {
  const blocks = []
  for (const slot of timeline) {
    const prev = blocks[blocks.length - 1]
    if (
      prev &&
      MERGE.has(slot.type) &&
      prev.type === slot.type &&
      prev.title === slot.title &&
      (prev.slot_id || '') === (slot.slot_id || '') &&
      (prev.subject_code || '') === (slot.subject_code || '')
    ) {
      prev.end = slot.hour + 1
    } else {
      blocks.push({ ...slot, start: slot.hour, end: slot.hour + 1 })
    }
  }
  return blocks
}

export default function Timeline24Hour({
  timeline = [],
  date,
  onMarkBusy,
  onClearSlot,
  onMoveTask,
  onCheckinTask,
  busy = false,
}) {
  const [busyModalSlot, setBusyModalSlot] = useState(null)
  const [busyReason, setBusyReason] = useState('')
  const [moveModalTask, setMoveModalTask] = useState(null)
  const [targetHour, setTargetHour] = useState(17)
  const [now, setNow] = useState(() => new Date())
  const scrollRef = useRef(null)

  const blocks = useMemo(() => toBlocks(timeline), [timeline])
  const isToday = date === format(now, 'yyyy-MM-dd')

  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 60_000)
    return () => clearInterval(t)
  }, [])

  // Open the grid at the current hour (today) or 6 AM (other days) instead of midnight.
  useEffect(() => {
    if (!scrollRef.current) return
    const target = isToday ? Math.max(0, now.getHours() - 1) : 6
    scrollRef.current.scrollTop = target * ROW
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [date, timeline.length])

  function openBusyModal(slot) {
    setBusyModalSlot(slot)
    setBusyReason('')
  }
  function handleConfirmBusy() {
    if (busyModalSlot && onMarkBusy) {
      onMarkBusy(date, busyModalSlot.hour, busyReason)
      setBusyModalSlot(null)
    }
  }
  function openMoveModal(slot) {
    setMoveModalTask(slot)
    setTargetHour(slot.hour ?? 17)
  }
  function handleConfirmMove() {
    if (moveModalTask && onMoveTask) {
      onMoveTask(moveModalTask.task_id, date, Number(targetHour))
      setMoveModalTask(null)
    }
  }

  const nowTop = (now.getHours() + now.getMinutes() / 60) * ROW

  return (
    <div>
      <div ref={scrollRef} className="relative max-h-[640px] overflow-y-auto rounded-2xl border border-brand-100 bg-white">
        <div className="relative" style={{ height: 24 * ROW }}>
          {/* hour lines + gutter labels (00:00 … 23:00, closing at 24:00) */}
          {Array.from({ length: 24 }, (_, h) => (
            <div key={h} className="absolute inset-x-0 border-t border-brand-100/80" style={{ top: h * ROW }}>
              <span className="absolute left-0 w-14 pr-2 pt-1 text-right font-mono text-[10.5px] text-ink/45">{hh(h)}</span>
            </div>
          ))}

          {blocks.map((b) => {
            const top = b.start * ROW + 2
            const height = (b.end - b.start) * ROW - 4
            const common = { top, height }

            if (b.type === 'free') {
              return (
                <button
                  key={`f${b.hour}`}
                  type="button"
                  disabled={busy}
                  onClick={() => openBusyModal(b)}
                  style={common}
                  className="group absolute left-16 right-2 flex items-center rounded-xl border border-dashed border-transparent px-3 text-[12px] text-ink/40 transition hover:border-brand-200 hover:bg-brand-50/70 focus:outline-none focus-visible:border-lk-blue [@media(hover:none)]:border-brand-100"
                >
                  <span className="opacity-0 transition group-hover:opacity-100 group-focus-visible:opacity-100 [@media(hover:none)]:opacity-100">
                    + Mark {hh(b.hour)} busy
                  </span>
                </button>
              )
            }

            const compact = height < 70
            const learning = b.type === 'learning'
            const done = learning && b.status === 'done'
            return (
              <div
                key={`${b.type}-${b.start}-${b.task_id || b.slot_id || ''}`}
                style={common}
                className={`absolute left-16 right-2 flex items-start justify-between gap-2 overflow-hidden rounded-xl border px-3 py-1.5 shadow-2xs ${STYLE[b.type] || STYLE.class} ${b.type === 'sleep' ? 'opacity-90' : ''}`}
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <p className={`truncate text-[13px] font-semibold ${done ? 'line-through opacity-60' : ''}`}>{b.title}</p>
                    <span className="hidden shrink-0 rounded-full bg-white/70 px-2 py-px text-[10px] font-semibold uppercase tracking-wide sm:inline">
                      {TAG[b.type]}
                    </span>
                  </div>
                  <p className="mt-0.5 truncate text-[11.5px] opacity-75">
                    {hh(b.start)}–{hh(b.end)}
                    {b.subject_code ? ` · ${b.subject_code}` : ''}
                    {b.room ? ` · ${b.room}` : ''}
                    {learning && b.subject_name ? ` · ${b.subject_name}` : ''}
                    {learning ? ` · ${b.minutes || 60} min` : ''}
                    {done ? ' · done ✓' : ''}
                  </p>
                  {!compact && b.type === 'sleep' && <p className="mt-1 text-[11px]">No study is scheduled in these hours.</p>}
                </div>

                <div className="flex shrink-0 items-center gap-1">
                  {learning && (
                    <>
                      {onCheckinTask && b.status !== 'done' && (
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => onCheckinTask({ task_id: b.task_id }, 'done')}
                          className="rounded-full bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white transition hover:bg-emerald-700 disabled:opacity-60"
                        >
                          ✓ Done
                        </button>
                      )}
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => openMoveModal(b)}
                        className="rounded-full border border-emerald-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-emerald-900 transition hover:bg-emerald-100 disabled:opacity-60"
                        title="Change study timing"
                      >
                        Move
                      </button>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => openBusyModal(b)}
                        className="rounded-full border border-amber-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-amber-900 transition hover:bg-amber-50 disabled:opacity-60"
                        title="Busy with something else? Study will be rescheduled"
                      >
                        Busy
                      </button>
                    </>
                  )}
                  {b.type === 'busy' && b.can_clear && onClearSlot && (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => onClearSlot(b.slot_id)}
                      className="rounded-full border border-amber-300 bg-white px-2.5 py-1 text-[11px] font-semibold text-amber-900 transition hover:bg-amber-100 disabled:opacity-60"
                    >
                      Free this hour
                    </button>
                  )}
                </div>
              </div>
            )
          })}

          {isToday && (
            <div className="pointer-events-none absolute left-12 right-0 z-10 flex items-center" style={{ top: nowTop }}>
              <span className="h-2.5 w-2.5 rounded-full bg-rose-500 ring-2 ring-white" />
              <span className="h-px flex-1 bg-rose-500" />
            </div>
          )}
        </div>
      </div>

      <div className="mt-3 flex flex-wrap gap-x-4 gap-y-1.5 text-[11.5px] text-ink/70">
        {[
          ['bg-lk-blue', 'College class'],
          ['bg-violet-500', 'Lab'],
          ['bg-emerald-500', 'AI study slot'],
          ['bg-amber-500', 'Busy'],
          ['bg-slate-300', 'Sleep / rest'],
        ].map(([c, l]) => (
          <span key={l} className="inline-flex items-center gap-1.5">
            <span className={`h-2 w-2 rounded-full ${c}`} />
            {l}
          </span>
        ))}
      </div>

      <Modal
        open={Boolean(busyModalSlot)}
        onClose={() => setBusyModalSlot(null)}
        title={busyModalSlot ? `Mark ${hh(busyModalSlot.hour)}–${hh(busyModalSlot.hour + 1)} as busy` : ''}
      >
        <div className="space-y-4">
          <p className="text-[13px] leading-relaxed text-ink/75">
            Busy with a college event, assignment or personal work? This hour is blocked and any study task planned in it moves to the
            next free hour.
          </p>
          <Field
            id="busy-reason"
            label="What are you busy with? (optional)"
            placeholder="e.g. College fest, commute, assignment submission"
            value={busyReason}
            onChange={(e) => setBusyReason(e.target.value)}
          />
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setBusyModalSlot(null)}>
              Cancel
            </Button>
            <Button onClick={handleConfirmBusy} disabled={busy}>
              Mark busy &amp; reschedule
            </Button>
          </div>
        </div>
      </Modal>

      <Modal open={Boolean(moveModalTask)} onClose={() => setMoveModalTask(null)} title="Change study timing">
        <div className="space-y-4">
          <p className="text-[13px] text-ink/75">
            Pick another hour for <b>{moveModalTask?.title}</b>:
          </p>
          <Field as="select" id="target-hour" label="New hour" value={targetHour} onChange={(e) => setTargetHour(e.target.value)}>
            {Array.from({ length: 24 }, (_, h) => (
              <option key={h} value={h}>
                {hh(h)} – {hh(h + 1)}
              </option>
            ))}
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setMoveModalTask(null)}>
              Cancel
            </Button>
            <Button onClick={handleConfirmMove} disabled={busy}>
              Move task
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
