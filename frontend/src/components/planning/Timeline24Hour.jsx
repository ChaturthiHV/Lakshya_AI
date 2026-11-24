import { useState } from 'react'
import Badge from '../ui/Badge'
import Button from '../ui/Button'
import Modal from '../ui/Modal'
import Field from '../ui/Field'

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
    setTargetHour(slot.hour || 17)
  }

  function handleConfirmMove() {
    if (moveModalTask && onMoveTask) {
      onMoveTask(moveModalTask.task_id, date, Number(targetHour))
      setMoveModalTask(null)
    }
  }

  return (
    <div className="space-y-3">
      {/* 24-Hour Timeline Header */}
      <div className="flex items-center justify-between border-b border-brand-100 pb-2 text-[12.5px] font-semibold text-ink/70">
        <span>Hour (0 to 24)</span>
        <span>Scheduled Commitment / AI Decision</span>
        <span>Dynamic Actions</span>
      </div>

      <div className="space-y-1.5">
        {timeline.map((slot) => {
          const isSleep = slot.type === 'sleep'
          const isCollege = slot.type === 'class' || slot.type === 'lab'
          const isLearning = slot.type === 'learning'
          const isBusy = slot.type === 'busy'
          const isFree = slot.type === 'free'

          return (
            <div
              key={slot.hour}
              className={`group flex flex-col sm:flex-row sm:items-center justify-between gap-3 rounded-2xl border px-3.5 py-2.5 transition ${
                isLearning
                  ? 'border-emerald-300 bg-emerald-50/70 shadow-xs'
                  : isCollege
                  ? 'border-blue-200 bg-blue-50/50'
                  : isBusy
                  ? 'border-amber-200 bg-amber-50/60'
                  : isSleep
                  ? 'border-slate-100 bg-slate-50/40 opacity-70'
                  : 'border-dashed border-brand-200 bg-white hover:bg-brand-50/30'
              }`}
            >
              {/* Hour Markdown Label: 0 next 1 next 2 ... */}
              <div className="flex items-center gap-2 sm:w-48 shrink-0">
                <span className="inline-flex items-center justify-center rounded-lg bg-navy/80 px-2 py-0.5 text-[11px] font-mono font-bold text-white shadow-2xs">
                  #{slot.hour}
                </span>
                <span className="text-[12.5px] font-semibold text-navy font-mono">{slot.label}</span>
              </div>

              {/* Slot Details */}
              <div className="flex-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`text-[13px] font-bold ${
                      isLearning
                        ? 'text-emerald-950'
                        : isCollege
                        ? 'text-blue-950'
                        : isBusy
                        ? 'text-amber-950'
                        : isSleep
                        ? 'text-slate-500'
                        : 'text-ink/80'
                    }`}
                  >
                    {slot.title}
                  </span>

                  {isCollege && (
                    <Badge tone="blue">
                      {slot.type === 'lab' ? '🔬 College Lab' : '🏫 College Class'}
                    </Badge>
                  )}
                  {isLearning && (
                    <Badge tone="green">
                      🎯 AI Learning ({slot.minutes || 60}m)
                    </Badge>
                  )}
                  {isBusy && <Badge tone="amber">🚫 Busy in Other Work</Badge>}
                  {isFree && <Badge tone="slate">⚡ Free Window</Badge>}
                </div>

                <div className="flex items-center gap-3 text-[11.5px] text-ink/65 mt-0.5">
                  {slot.subject_code && <span>Code: {slot.subject_code}</span>}
                  {slot.room && <span>Room: {slot.room}</span>}
                  {isLearning && slot.subject_name && <span>Subject: {slot.subject_name}</span>}
                </div>
              </div>

              {/* Dynamic Action Buttons */}
              <div className="flex items-center gap-1.5 shrink-0 self-end sm:self-center">
                {isLearning && (
                  <>
                    {onCheckinTask && slot.status !== 'done' && (
                      <button
                        type="button"
                        onClick={() => onCheckinTask({ task_id: slot.task_id }, 'done')}
                        className="rounded-lg bg-emerald-600 px-2.5 py-1 text-[11.5px] font-semibold text-white hover:bg-emerald-700 transition"
                      >
                        ✓ Done
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => openMoveModal(slot)}
                      className="rounded-lg border border-brand-200 bg-white px-2 py-1 text-[11.5px] font-medium text-navy hover:bg-brand-50 transition"
                      title="Change study timing"
                    >
                      Change Timing
                    </button>
                    <button
                      type="button"
                      onClick={() => openBusyModal(slot)}
                      className="rounded-lg border border-amber-300 bg-amber-50 px-2 py-1 text-[11.5px] font-medium text-amber-900 hover:bg-amber-100 transition"
                      title="Busy with other work? Shift learning automatically"
                    >
                      Can&apos;t do / Busy
                    </button>
                  </>
                )}

                {isFree && (
                  <button
                    type="button"
                    onClick={() => openBusyModal(slot)}
                    className="opacity-0 group-hover:opacity-100 rounded-lg border border-slate-200 px-2 py-1 text-[11.5px] font-medium text-ink/70 hover:bg-slate-100 transition"
                  >
                    + Mark Busy
                  </button>
                )}

                {isBusy && slot.can_clear && onClearSlot && (
                  <button
                    type="button"
                    onClick={() => onClearSlot(slot.slot_id)}
                    className="rounded-lg border border-amber-200 bg-white px-2 py-1 text-[11.5px] font-medium text-amber-800 hover:bg-amber-50 transition"
                  >
                    Free this hour
                  </button>
                )}
              </div>
            </div>
          )
        })}
      </div>

      {/* Modal: Mark Slot as Busy in Other Work */}
      <Modal
        open={Boolean(busyModalSlot)}
        onClose={() => setBusyModalSlot(null)}
        title={`Mark Hour #${busyModalSlot?.hour} (${busyModalSlot?.label}) as Busy`}
      >
        <div className="space-y-4">
          <p className="text-[13px] text-ink/75 leading-relaxed">
            Busy with college event, assignment, or personal work at this hour? Our AI will automatically free this slot and reschedule any displaced study task to the next available free learning hour.
          </p>

          <Field
            id="busy-reason"
            label="What are you busy with? (Optional)"
            placeholder="e.g. College Fest, Commute, Assignment submission, Doctor appointment"
            value={busyReason}
            onChange={(e) => setBusyReason(e.target.value)}
          />

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setBusyModalSlot(null)}>
              Cancel
            </Button>
            <Button tone="amber" onClick={handleConfirmBusy} disabled={busy}>
              Mark Busy & Reschedule
            </Button>
          </div>
        </div>
      </Modal>

      {/* Modal: Change Learning Timing Dynamically */}
      <Modal
        open={Boolean(moveModalTask)}
        onClose={() => setMoveModalTask(null)}
        title="Change Learning Timing"
      >
        <div className="space-y-4">
          <p className="text-[13px] text-ink/75">
            Select an alternative hour to study <b>{moveModalTask?.title}</b>:
          </p>

          <Field
            as="select"
            id="target-hour"
            label="Pick New Hour (0 to 23)"
            value={targetHour}
            onChange={(e) => setTargetHour(e.target.value)}
          >
            {Array.from({ length: 24 }).map((_, h) => {
              const startStr = String(h).padStart(2, '0') + ':00'
              const endStr = String(h + 1).padStart(2, '0') + ':00'
              return (
                <option key={h} value={h}>
                  Hour #{h} ({startStr} - {endStr})
                </option>
              )
            })}
          </Field>

          <div className="flex justify-end gap-2 pt-2">
            <Button variant="outline" onClick={() => setMoveModalTask(null)}>
              Cancel
            </Button>
            <Button onClick={handleConfirmMove} disabled={busy}>
              Move Task Timing
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
