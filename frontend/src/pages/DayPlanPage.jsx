import { TimetableUpload } from '../components/TimetableUpload'
import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Empty, Icon, Modal } from '../ui'
import { planChanged } from '../alarmSettings'
import { AlarmSettingsCard } from '../components/AlarmManager'
import { RoutineEditor } from '../components/RoutineEditor'
import { DayWheel, TipCard, blockColor, tipOf, routineEditOf } from '../components/DayWheel'
import { AiPlanner } from '../components/AiPlanner'

// Local-date helpers (toISOString() would give the UTC date, which is yesterday early morning in IST)
const localISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const fromISO = (s) => new Date(`${s}T00:00:00`)
const addDays = (s, n) => {
  const d = fromISO(s)
  d.setDate(d.getDate() + n)
  return localISO(d)
}
const toMin = (t) => {
  const [h, m] = String(t || '0:0').split(':')
  return Number(h) * 60 + Number(m || 0)
}
const hhmmOf = (m) => {
  const n = ((Math.round(m) % 1440) + 1440) % 1440
  return `${String(Math.floor(n / 60)).padStart(2, '0')}:${String(n % 60).padStart(2, '0')}`
}
const isValidWindow = (fromStr, toStr) => {
  if (!fromStr || !toStr) return false
  const f = toMin(fromStr)
  const t = toMin(toStr)
  return t > f || (f >= 18 * 60 && t > 0 && t < 240)
}
const fmtMin = (m) => (m >= 60 ? `${Math.floor(m / 60)}h${m % 60 ? ` ${m % 60}m` : ''}` : `${m}m`)
const longDate = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' })
const shortDay = (s) => fromISO(s).toLocaleDateString(undefined, { weekday: 'short', day: 'numeric', month: 'short' })
const relDay = (s, today) => (s === today ? 'Today' : s === addDays(today, 1) ? 'Tomorrow' : s === addDays(today, -1) ? 'Yesterday' : shortDay(s))
const ceil5 = (m) => Math.ceil(m / 5) * 5

const LAYER = {
  L0_free: { label: 'Free time', color: 'var(--ln)' },
  L1_sleep: { label: 'Sleep', color: '#c9d3f5', quiet: true },
  L2_latenight: { label: 'Late night', color: '#e6defa', quiet: true },
  L2_routine: { label: 'Routine', color: '#c9d3f5', quiet: true },
  L3_travel: { label: 'Travel', color: '#8a8fb8' },
  L4_classes: { label: 'Class', color: '#8a8fb8' },
  L5_calendar: { label: 'Calendar', color: 'var(--bad)' },
  L6_life: { label: 'Busy', color: 'var(--bad)' },
  L7_study_academic: { label: 'Study', color: 'var(--ac)' },
  L7_study_career: { label: 'Career', color: 'var(--ac2)' },
  L7_study_learning: { label: 'Self-learning', color: 'var(--ok)' },
  L7_buffer: { label: 'Buffer', color: 'var(--ln)' },
}

const TYPES = [
  ['busy', 'Busy'],
  ['holiday', 'Holiday (no classes)'],
  ['class_cancelled', 'Classes cancelled'],
  ['class_extended', 'Class extended'],
  ['extra_class', 'Extra class'],
  ['unwell', 'Unwell / low energy'],
]

const EXAMPLES = [
  'Busy tomorrow from 2 to 6',
  'Friday is a holiday',
  'Lab got extended till 5 pm today',
  'Not feeling well today',
  'I am done',
  'Need 30 more minutes',
]

const LANGS = [
  ['en-IN', 'English'],
  ['hi-IN', 'Hindi'],
  ['kn-IN', 'Kannada'],
  ['ta-IN', 'Tamil'],
  ['te-IN', 'Telugu'],
  ['ml-IN', 'Malayalam'],
]

const SR = typeof window !== 'undefined' ? window.SpeechRecognition || window.webkitSpeechRecognition : null

export function DayPlanPage() {
  const { user, toast } = useApp()
  const today = localISO(new Date())
  const [dateStr, setDateStr] = useState(today)
  const [timeline, setTimeline] = useState(null)
  const [tomorrowTasks, setTomorrowTasks] = useState([]) // tomorrow's auto-placed tasks, offered when today has spare time
  const [routineData, setRoutineData] = useState(null)
  const [targets, setTargets] = useState([])
  const [slotForm, setSlotForm] = useState({ day_of_week: 0, start_time: '09:00', end_time: '10:00', label: '' })
  const [routineModal, setRoutineModal] = useState(false)
  const [targetForm, setTargetForm] = useState({
    title: '',
    target_type: 'course',
    hours_per_day: 1.5,
    total_hours_needed: 18,
    hard_deadline: addDays(today, 14),
    deadline_time: '21:00',
  })

  // "Tell Lakshya" state
  const [say, setSay] = useState('')
  const [lang, setLang] = useState('en-IN')
  const [listening, setListening] = useState(false)
  const [changes, setChanges] = useState(null) // list of structured changes the AI understood
  const [commands, setCommands] = useState(null) // task commands: done / more time / move / skip
  const [source, setSource] = useState('')
  const [preview, setPreview] = useState(null)
  const [busy, setBusy] = useState('')
  const recRef = useRef(null)

  // Day wheel: selection and the last drag (so it can be undone)
  const [sel, setSel] = useState(null) // { kind: 'task', id } | { kind: 'free', start, end } | { kind: 'add' } | { kind: 'info', block }
  const [lastMove, setLastMove] = useState(null)
  const [fromTime, setFromTime] = useState('') // 'Re-plan from' time (HH:MM); empty means now
  const [rowTip, setRowTip] = useState(null) // hover card for the plan list
  // Interactive "Which tasks?" adaptive rescheduler modal & Tell Lakshya per-task overrides
  const [adaptivePrompt, setAdaptivePrompt] = useState(null)
  const [taskChoices, setTaskChoices] = useState({})
  const [previewChoices, setPreviewChoices] = useState({ keep: [], move: [], skip: [] })

  const openAdaptiveModal = (promptData) => {
    if (!promptData?.tasks?.length) return
    const init = {}
    promptData.tasks.forEach((t) => {
      init[t.id] = {
        action: t.recommended_action || (t.fits_today ? 'keep' : 'move_best_day'),
        to_date: t.suggested_date || addDays(promptData.date_str, 1),
        duration_minutes: Math.max(15, Math.floor((t.duration_minutes || 60) / 2 / 5) * 5),
      }
    })
    setTaskChoices(init)
    setAdaptivePrompt(promptData)
  }

  const askWhichTasks = async () => {
    try {
      const res = await api(`/api/student/planning/planner/adaptive-prompt/${dateStr}`)
      if (res?.needed && res.tasks?.length) {
        openAdaptiveModal(res)
        return
      }
      // Even if day isn't overflowing, let the student choose which tasks to keep, move, shorten, or skip!
      if (!dayTasks.length) {
        toast('Add at least one task on this day first.')
        return
      }
      openAdaptiveModal({
        needed: true,
        date_str: dateStr,
        reason: `Choose which tasks to keep on ${relDay(dateStr, today)}, move to another day, shorten, or skip.`,
        tasks: dayTasks.map((t) => ({
          id: t.id,
          title: t.title,
          kind: t.kind,
          duration_minutes: t.minutes,
          fits_today: true,
          current_slot: `${t.startH}-${t.endH}`,
          recommended_action: 'keep',
          suggested_date: addDays(dateStr, 1),
        })),
      })
    } catch (ex) {
      toast(ex.message)
    }
  }

  const applyAdaptiveChoices = async () => {
    if (!adaptivePrompt) return
    setBusy('adaptive')
    try {
      const decisions = adaptivePrompt.tasks.map((t) => {
        const c = taskChoices[t.id] || { action: 'keep' }
        return {
          task_id: t.id,
          action: c.action,
          to_date: c.action === 'move_date' ? c.to_date : undefined,
          duration_minutes: c.action === 'shorten' ? Number(c.duration_minutes || 30) : undefined,
        }
      })
      const res = await api('/api/student/planning/planner/adaptive-reschedule', {
        method: 'POST',
        body: { date_str: adaptivePrompt.date_str, decisions, horizon_days: 7 },
      })
      toast(res.why_changed)
      setAdaptivePrompt(null)
      load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const load = async () => {
    if (!user) return
    const [tl, rt, tg] = await Promise.all([
      api(`/api/student/planning/day/${dateStr}`),
      api('/api/student/planning/routine'),
      api('/api/student/planning/targets'),
    ])
    setTimeline(tl)
    // spare time today? then tomorrow's flexible tasks can be brought forward
    if (dateStr === today) {
      try {
        const tm = await api(`/api/student/planning/day/${addDays(today, 1)}`)
        const seen = new Map()
        tm.blocks.forEach((b) => {
          if (!b.task_id || b.task_status === 'done' || b.fixed) return
          const cur = seen.get(b.task_id) || { id: b.task_id, title: b.title.replace(/\(cont\.\)/, '').trim(), minutes: 0 }
          cur.minutes += b.duration_min
          seen.set(b.task_id, cur)
        })
        setTomorrowTasks([...seen.values()])
      } catch {
        setTomorrowTasks([])
      }
    } else setTomorrowTasks([])
    setRoutineData(rt)
    setTargets(tg)
    planChanged() // alarms re-read the plan
  }

  // keep the NOW marker and the plan fresh while the page is open
  useEffect(() => {
    if (!user || dateStr !== today) return undefined
    const t = setInterval(async () => {
      try {
        setTimeline(await api(`/api/student/planning/day/${dateStr}`))
      } catch {
        /* next tick */
      }
    }, 60000)
    return () => clearInterval(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, dateStr])

  useEffect(() => {
    load().catch((ex) => toast(ex.message))
  }, [user, dateStr])

  useEffect(() => () => recRef.current?.stop?.(), [])

  /* ---------- Tell Lakshya ---------- */
  const startListening = () => {
    if (!SR) {
      toast('Voice input is not supported in this browser. Please type instead (Chrome or Edge work best).')
      return
    }
    if (listening) {
      recRef.current?.stop()
      return
    }
    const rec = new SR()
    rec.lang = lang
    rec.interimResults = true
    rec.continuous = false
    let finalText = ''
    rec.onresult = (ev) => {
      let interim = ''
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const t = ev.results[i][0].transcript
        if (ev.results[i].isFinal) finalText += `${t} `
        else interim += t
      }
      setSay((finalText + interim).trim())
    }
    rec.onerror = (ev) => {
      setListening(false)
      toast(ev.error === 'not-allowed' ? 'Microphone permission is blocked. Allow it in the browser, or type instead.' : 'Could not hear that. Try again or type.')
    }
    rec.onend = () => setListening(false)
    recRef.current = rec
    setListening(true)
    setSay('')
    rec.start()
  }

  const understand = async (text = say) => {
    if (text.trim().length < 3) return
    setBusy('interpret')
    setPreview(null)
    try {
      const res = await api('/api/student/planning/planner/interpret', { method: 'POST', body: { text } })
      setCommands(res.commands?.length ? res.commands : null)
      setChanges(res.changes?.length ? res.changes : null)
      setSource(res.source)
      if (!res.commands?.length && !res.changes?.length) {
        toast('I could not find anything to change. Try "I am busy tomorrow 2 to 6" or "I finished DBMS".')
      }
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const commandLabel = (c) =>
    ({
      done: `Mark done: ${c.task_title}`,
      extend: `Give ${c.minutes} more min: ${c.task_title}`,
      postpone: `Move to ${shortDay(c.to_date)}: ${c.task_title}`,
      skip: `Skip: ${c.task_title}`,
    })[c.action]

  const applyCommands = async () => {
    setBusy('cmd')
    try {
      const body = { commands: commands.map(({ action, task_id, minutes, to_date }) => ({ action, task_id, minutes, to_date })) }
      const res = await api('/api/student/planning/planner/commands/apply', { method: 'POST', body })
      toast(res.notes.join(' '))
      setCommands(null)
      if (!changes) setSay('')
      load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const editChange = (i, patch) => {
    setChanges(changes.map((c, idx) => (idx === i ? { ...c, ...patch } : c)))
    setPreview(null)
  }

  const addManual = () => {
    setChanges([...(changes || []), { type: 'busy', title: 'Busy', start_date: dateStr, end_date: dateStr, start_time: '09:00', end_time: '17:00', reason: '' }])
    setPreview(null)
  }

  const runPreview = async (overrideChoices = previewChoices) => {
    setBusy('preview')
    try {
      setPreview(
        await api('/api/student/planning/planner/preview', {
          method: 'POST',
          body: {
            changes,
            keep_task_ids: overrideChoices.keep,
            move_task_ids: overrideChoices.move,
            skip_task_ids: overrideChoices.skip,
          },
        }),
      )
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const setPreviewTaskRole = (taskId, role) => {
    const next = {
      keep: previewChoices.keep.filter((x) => x !== taskId),
      move: previewChoices.move.filter((x) => x !== taskId),
      skip: previewChoices.skip.filter((x) => x !== taskId),
    }
    if (role === 'keep') next.keep.push(taskId)
    else if (role === 'move') next.move.push(taskId)
    else if (role === 'skip') next.skip.push(taskId)
    setPreviewChoices(next)
    runPreview(next)
  }

  const apply = async () => {
    setBusy('apply')
    try {
      const res = await api('/api/student/planning/planner/apply', {
        method: 'POST',
        body: {
          changes,
          keep_task_ids: previewChoices.keep,
          move_task_ids: previewChoices.move,
          skip_task_ids: previewChoices.skip,
        },
      })
      toast(res.why_changed)
      setChanges(null)
      setPreview(null)
      setPreviewChoices({ keep: [], move: [], skip: [] })
      setSay('')
      if (res.first_date) setDateStr(res.first_date)
      else load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const undoLast = async () => {
    const res = await api('/api/student/planning/reschedule/undo', { method: 'POST' })
    toast(res.undone ? `Undone. Restored ${res.restored_tasks} task(s)${res.removed_changes ? ` and removed ${res.removed_changes} change(s)` : ''}.` : res.message)
    load()
  }

  /* ---------- Timeline actions ---------- */
  const checkin = async (taskId, status) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/checkin`, { method: 'PUT', body: { status } })
      if (res.note) toast(res.note)
      else if (status === 'done') toast('Marked done')
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const extendTask = async (taskId, minutes, side = 'end') => {
    const old = spanOf(taskId)
    if (old && touchesPast(old, side === 'start' ? old.s - minutes : old.s, side === 'end' ? old.e + minutes : old.e)) return
    const mine = (timeline?.blocks || []).filter((b) => b.task_id === taskId)
    if (minutes > 0 && mine.length === 1) {
      const t = mine[0]
      const lo = side === 'start' ? t.start_min - minutes : t.end_min
      const hi = side === 'start' ? t.start_min : t.end_min + minutes
      for (const x of timeline.blocks.filter((b) => b.layer === 'L2_routine' && b.start_min < hi && lo < b.end_min)) {
        const from = side === 'end' ? hi : x.start_min
        const to = side === 'start' ? lo : x.end_min
        if (routineEditOf(x) && to - from >= 5) await resizeRoutine(x, from, to)
      }
    }
    if (mine.length === 1) {
      const s = side === 'start' ? Math.max(0, mine[0].start_min - minutes) : mine[0].start_min
      const e = side === 'end' ? Math.min(1440, mine[0].end_min + minutes) : mine[0].end_min
      if (e - s >= 5) showResize((b) => b.task_id === taskId, s, e)
    }
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/extend`, { method: 'POST', body: { extra_minutes: minutes, side } })
      toast(res.note)
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // plan the rest of the day again from a chosen time (default: now)
  const rescheduleFrom = async () => {
    const nowM = timeline?.now_minutes
    const from = fromTime || (dateStr === today && nowM != null ? hhmmOf(nowM) : '00:00')
    setBusy('replan')
    try {
      const res = await api('/api/student/planning/tasks/reschedule-from', { method: 'POST', body: { date_str: dateStr, from_time: from } })
      toast(res.note)
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
    load()
  }

  const postponeTask = async (taskId) => {
    try {
      await api(`/api/student/planning/tasks/${taskId}/move`, { method: 'POST', body: { to_date: addDays(dateStr, 1) } })
      toast('Moved to tomorrow')
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // Wheel: move / stretch / shrink a task. Everything after it is pushed later or pulled earlier around it.
  // bath, a meal, free time or sleep: drag either end on the wheel, for this day
  const resizeRoutine = async (b, startMin, endMin, partOfDrag = false) => {
    if (touchesPast({ s: b.start_min, e: b.end_min }, startMin, endMin)) return
    if (b.filler) {
      // a suggested slot becomes the student's own task at the new time; whatever it frees up is filled again
      await addTaskOnWheel({ title: b.fill_kind === 'break' ? (b.title || 'Break') : b.title, kind: b.fill_kind === 'academic' ? 'academic' : 'learning', start: startMin, end: Math.min(1439, endMin) }) // a resized break is kept as a task named Break; whatever it frees is filled again
      return
    }
    if (!partOfDrag) {
      const trims = []
      for (const x of timeline?.blocks || []) {
        if (x.task_id || x.layer !== 'L2_routine' || x.title === b.title || x.end_min <= startMin || x.start_min >= endMin) continue
        if (x.start_min >= b.start_min ? x.end_min - endMin < 5 : startMin - x.start_min < 5) return toast(`${x.title} is in the way. Shorten or move it first.`)
        trims.push(x.start_min >= b.start_min ? [x, endMin, x.end_min] : [x, x.start_min, startMin])
      }
      showResize((x) => !x.task_id && x.title === b.title && x.start_min === b.start_min, startMin, endMin)
      for (const [x, s, e] of trims) await resizeRoutine(x, s, e, true)
    }
    try {
      const res = await api('/api/student/planning/routine-item/resize', { method: 'POST', body: { date_str: dateStr, title: b.title, start_min: startMin, end_min: endMin, layer: b.layer, old_start_min: b.start_min, old_end_min: b.end_min, event_id: b.event_id ?? null } })
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    if (!partOfDrag) load()
  }

  // every piece of a split task keeps its own time
  const resizePieces = async (taskId, pieces) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/pieces`, { method: 'PUT', body: { pieces } })
      toast(res.note)
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // show the new size at once; the reload after saving corrects it if the server decides otherwise
  const showResize = (match, s, e) =>
    setTimeline((tl) => {
      if (!tl || tl.blocks.filter(match).length !== 1) return tl
      return { ...tl, blocks: tl.blocks.map((b) => (match(b) ? { ...b, start_min: s, end_min: e, duration_min: e - s, start_hhmm: hhmmOf(s), end_hhmm: hhmmOf(e) } : b)) }
    })

  // finished time is read-only
  const lockMin = () => {
    const d = new Date()
    return dateStr < today ? 1440 : dateStr === today ? d.getHours() * 60 + d.getMinutes() : 0
  }
  const touchesPast = (old, s, e) => {
    const L = lockMin()
    const bad = old ? old.e <= L || (s !== old.s && (old.s < L || s < L)) || (e !== old.e && e < L) : s < L
    if (bad) toast('That time is already over, so it cannot be changed.')
    return bad
  }
  const spanOf = (taskId) => {
    const mine = (timeline?.blocks || []).filter((b) => b.task_id === taskId)
    return mine.length ? { s: Math.min(...mine.map((b) => b.start_min)), e: Math.max(...mine.map((b) => b.end_min)) } : null
  }

  const moveTaskOnWheel = async (taskId, startMin, endMin) => {
    if (touchesPast(spanOf(taskId), startMin, endMin)) return
    showResize((b) => b.task_id === taskId, startMin, endMin)
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/window`, { method: 'PUT', body: { start_time: hhmmOf(startMin), end_time: hhmmOf(endMin) } })
      setLastMove({ id: taskId, previous: res.previous })
      setSel({ kind: 'task', id: taskId })
      toast(res.note)
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // Panel under the wheel: rename / change the kind of a task, or delete it (the rest flows into the gap)
  const editTask = async (taskId, patch) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}`, { method: 'PUT', body: patch })
      toast('Task updated')
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  // sleep, meals, bath, free time, travel, classes, busy blocks and calendar events: remove or change any of them
  const blockOps = {
    remove: async (b, scope = 'day') => {
      const what = scope === 'always' ? `Remove "${b.title}" from your routine on every day like this?` : `Remove "${b.title}" for ${dateStr === today ? 'today' : 'this day'}? You can put it back.`
      if (!window.confirm(what)) return
      try {
        const res = await api('/api/student/planning/routine-item/remove', { method: 'POST', body: { date_str: dateStr, title: b.title, scope } })
        setSel(null)
        toast(res.note)
      } catch (ex) {
        toast(ex.message)
      }
      load()
    },
    restore: async (title) => {
      try {
        const res = await api('/api/student/planning/routine-item/restore', { method: 'POST', body: { date_str: dateStr, title } })
        toast(res.note)
      } catch (ex) {
        toast(ex.message)
      }
      load()
    },
    cancelClass: async (b) => {
      if (!window.confirm(`Skip "${b.title}" ${dateStr === today ? 'today' : 'on this day'}? Your weekly timetable stays the same.`)) return
      try {
        await api('/api/student/planning/timetable/exceptions', { method: 'POST', body: { date_str: dateStr, action: 'cancelled', start_time: hhmmOf(b.start_min), end_time: hhmmOf(b.end_min), label: String(b.title || 'Class').slice(0, 150) } })
        setSel(null)
        toast('Class skipped for the day')
      } catch (ex) {
        toast(ex.message)
      }
      load()
    },
    editLife: async (id, patch) => {
      try {
        const res = await api(`/api/student/planning/life-events/${id}`, { method: 'PUT', body: patch })
        toast(res.note)
      } catch (ex) {
        toast(ex.message)
      }
      load()
    },
    deleteLife: async (b) => {
      if (!window.confirm(`Delete "${b.title}"?`)) return
      try {
        const res = await api(`/api/student/planning/life-events/${b.life_event_id}`, { method: 'DELETE' })
        setSel(null)
        toast(res.note)
      } catch (ex) {
        toast(ex.message)
      }
      load()
    },
    deleteEvent: async (b) => {
      if (!window.confirm(`Delete "${b.title}" from your calendar?`)) return
      try {
        await api(`/api/student/planning/calendar/events/${b.event_id}`, { method: 'DELETE' })
        setSel(null)
        toast('Calendar event deleted')
      } catch (ex) {
        toast(ex.message)
      }
      load()
    },
  }

  const deleteTask = async (taskId, title) => {
    const old = spanOf(taskId)
    if (old && touchesPast(old, old.s, old.e)) return
    if (!window.confirm(`Delete "${title}"? The tasks after it move up into the gap.`)) return
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}`, { method: 'DELETE' })
      setSel(null)
      setLastMove(null)
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const addTaskOnWheel = async ({ title, kind, start, end, date }) => {
    const day = date || dateStr
    if (day === dateStr && touchesPast(null, start, end)) return
    try {
      const res = await api('/api/student/planning/tasks', { method: 'POST', body: { title, kind, scheduled_date: day, start_time: hhmmOf(start), end_time: hhmmOf(end) } })
      setLastMove(null)
      if (day !== dateStr) setDateStr(day)
      setSel({ kind: 'task', id: res.id })
      toast(res.note)
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const releaseTask = async (taskId, duration) => {
    try {
      const res = await api(`/api/student/planning/tasks/${taskId}/unfix`, { method: 'PUT', body: duration ? { duration_minutes: duration } : {} })
      toast(res.note)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const undoWheelMove = async () => {
    if (!lastMove) return
    const { id, previous } = lastMove
    setLastMove(null)
    if (previous?.fixed && previous.start_time) await moveTaskOnWheel(id, toMin(previous.start_time), toMin(previous.end_time))
    else await releaseTask(id, previous?.duration_minutes)
  }

  const pullToToday = async (taskId, title) => {
    try {
      await api(`/api/student/planning/tasks/${taskId}/move`, { method: 'POST', body: { to_date: today } })
      toast(`${title} brought forward to today`)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const clearTasks = async (all) => {
    if (!window.confirm(all ? 'Remove every task on all days, done or not? Your college timetable stays.' : 'Remove every task on this day, done or not? Your college timetable stays.')) return
    try {
      const res = await api(`/api/student/planning/tasks?include_done=true${all ? '' : `&date_str=${dateStr}`}`, { method: 'DELETE' })
      setSel(null)
      toast(`${res.removed} task(s) removed`)
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const rollToToday = async (ids) => {
    try {
      for (const id of ids) await api(`/api/student/planning/tasks/${id}/move`, { method: 'POST', body: { to_date: today } })
      toast(`${ids.length} unfinished task(s) moved to today`)
      setDateStr(today)
    } catch (ex) {
      toast(ex.message)
      load()
    }
  }

  const postponeAllUnfit = async () => {
    try {
      for (const t of timeline.unplaced_tasks) await api(`/api/student/planning/tasks/${t.id}/move`, { method: 'POST', body: { to_date: addDays(dateStr, 1) } })
      toast('Moved to tomorrow')
    } catch (ex) {
      toast(ex.message)
    }
    load()
  }

  const addSlot = async (e) => {
    e.preventDefault()
    if (!slotForm.label.trim() || slotForm.end_time <= slotForm.start_time) {
      toast('Add a class name and make sure it ends after it starts.')
      return
    }
    try {
      await api('/api/student/planning/timetable/slots?keep_shared=true', {
        method: 'POST',
        body: { ...slotForm, day_of_week: Number(slotForm.day_of_week), label: slotForm.label.trim() },
      })
      setSlotForm({ ...slotForm, label: '' })
      toast('Class added. Your day is rebuilt around it.')
      load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const removeSlot = async (id) => {
    try {
      await api(`/api/student/planning/timetable/slots/${id}`, { method: 'DELETE' })
      load()
    } catch (ex) {
      toast(ex.message)
    }
  }

  /* ---------- Courses, Projects & Targets ---------- */
  const addTarget = async (e) => {
    e.preventDefault()
    setBusy('target')
    try {
      const hPerDay = Math.max(0.5, Number(targetForm.hours_per_day || 1))
      const res = await api('/api/student/planning/targets', {
        method: 'POST',
        body: {
          title: targetForm.title,
          target_type: targetForm.target_type || 'course',
          mode: 'hours_per_day',
          value: hPerDay,
          hours_per_day: hPerDay,
          total_hours_needed: Number(targetForm.total_hours_needed || 0),
          hard_deadline: targetForm.hard_deadline || null,
          deadline_time: targetForm.deadline_time || null,
          prepare_plan: true,
        },
      })
      setTargetForm({
        title: '',
        target_type: 'course',
        hours_per_day: 1.5,
        total_hours_needed: 18,
        hard_deadline: addDays(today, 14),
        deadline_time: '21:00',
      })
      toast(res.plan?.why_changed || 'Added and prepared your daily plan!')
      if (res.adaptive_prompt?.needed) openAdaptiveModal(res.adaptive_prompt)
      load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const preparePlanFromTargets = async () => {
    setBusy('prepare')
    try {
      const res = await api('/api/student/planning/planner/auto/apply', { method: 'POST', body: { days: 7 } })
      toast(res.why_changed || 'Daily plan prepared!')
      load()
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy('')
    }
  }

  const removeTarget = async (id) => {
    await api(`/api/student/planning/targets/${id}`, { method: 'DELETE' })
    load()
  }

  const savePrefs = async (patch) => {
    await api('/api/student/planning/study-preferences', { method: 'PUT', body: { ...routineData.study_preferences, ...patch } })
    toast('Saved')
    load()
  }

  if (!user) return <Empty t="Daily plan" d="Sign in to see your day, tell Lakshya about changes, and get your timetable rescheduled." />
  if (!timeline) return <div className="card">Building your day...</div>

  const noClassReason = timeline.is_holiday
    ? `Holiday${timeline.day_marks.find((m) => m.event_type === 'holiday' || m.event_type === 'fest') ? `: ${timeline.day_marks.find((m) => m.event_type === 'holiday' || m.event_type === 'fest').title}` : ''}`
    : timeline.is_weekend
      ? 'Weekend'
      : !timeline.in_class_period
        ? timeline.class_period?.start && dateStr < timeline.class_period.start
          ? `Classes begin ${shortDay(timeline.class_period.start)}`
          : 'After the last working day'
        : null

  // ---- derived: task list, spare time, unfinished tasks on past days ----
  const taskMap = new Map()
  timeline.blocks.forEach((b) => {
    if (!b.task_id) return
    const cur = taskMap.get(b.task_id) || { id: b.task_id, title: b.title.replace(/\(cont\.\)/, '').trim(), start: b.start_min, startH: b.start_hhmm, end: b.end_min, endH: b.end_hhmm, minutes: 0, status: b.task_status, fixed: b.fixed, kind: b.task_kind, source: b.task_source, blk: b }
    cur.minutes += b.duration_min
    if (b.end_min > cur.end) { cur.end = b.end_min; cur.endH = b.end_hhmm }
    taskMap.set(b.task_id, cur)
  })
  const dayTasks = [...taskMap.values()].sort((a, b) => a.start - b.start)
  const otherBlocks = timeline.blocks.filter((b) => ['L3_travel', 'L4_classes', 'L5_calendar', 'L6_life'].includes(b.layer))
  const nowM = timeline.now_minutes
  const freeRuns = (() => {
    const occ = timeline.blocks
      .filter((b) => b.layer !== 'L0_free' && b.layer !== 'L2_latenight' && !b.non_blocking)
      .map((b) => [b.start_min, b.end_min])
      .sort((a, b) => a[0] - b[0])
    const startB = nowM != null ? ceil5(nowM) : 360
    const endB = timeline.routine_saved ? 1440 : 1320
    const gaps = []
    let cur = startB
    for (const [os, oe] of occ) {
      if (oe <= cur) continue
      if (os > cur) gaps.push({ start: cur, end: os })
      cur = Math.max(cur, ceil5(oe))
    }
    if (endB > cur) gaps.push({ start: cur, end: endB })
    return gaps.filter((r) => r.end - r.start >= 5)
  })()
  const maxFree = freeRuns.reduce((m, r) => Math.max(m, r.end - r.start), 0)
  const pullable = dateStr === today && !timeline.unplaced_tasks.length && maxFree >= 20 ? tomorrowTasks.filter((t) => t.minutes <= maxFree).slice(0, 2) : []
  const isPastDay = dateStr < today
  const unfinishedPast = dateStr < today ? dayTasks.filter((t) => t.status !== 'done').map((t) => t.id) : []

  return (
    <div className="grid gap-3 pro">
      {/* Slim header: day + yesterday / today / tomorrow */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-1">
        <div>
          <h3 className="mb-0">{longDate(dateStr)}</h3>
          <small className="mut flex flex-wrap gap-x-3">
            <b>{relDay(dateStr, today)}</b>
            {isPastDay && <span>· View only: this day is over</span>}
            {noClassReason ? <span>{noClassReason}</span> : timeline.has_classes ? <span>Class day</span> : <span>No classes scheduled</span>}
            {timeline.day_marks
              .filter((m) => !['holiday', 'fest'].includes(m.event_type))
              .slice(0, 2)
              .map((m) => (
                <span key={m.title}>· {m.title}</span>
              ))}
          </small>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className="btn s g" onClick={() => setDateStr(addDays(dateStr, -1))} aria-label="Previous day" title="Previous day">
            ‹
          </button>
          {[['Yesterday', addDays(today, -1)], ['Today', today], ['Tomorrow', addDays(today, 1)]].map(([label, d]) => (
            <button key={label} type="button" className={`btn s ${dateStr === d ? '' : 'g'}`} aria-pressed={dateStr === d} onClick={() => setDateStr(d)}>
              {label}
            </button>
          ))}
          <button type="button" className="btn s g" onClick={() => setDateStr(addDays(dateStr, 1))} aria-label="Next day" title="Next day">
            ›
          </button>
          <button type="button" className="btn s g" onClick={() => setRoutineModal(true)}>
            Settings
          </button>
        </div>
      </div>

      {/* Wheel first, controls beside it */}
      <div className="dp-split">
        <div className="dp-wheel">
          <button type="button" className="btn s g mb-2" onClick={() => load().then(() => toast('Refreshed')).catch((ex) => toast(ex.message))}>
            ↻ Refresh
          </button>
          <DayWheel timeline={timeline} selected={sel} onSelect={setSel} onMove={moveTaskOnWheel} onExtend={extendTask} onRoutineResize={resizeRoutine} onPreview={(b, s, e) => showResize((x) => (b.task_id ? x.task_id === b.task_id : !x.task_id && x.title === b.title && x.start_min === b.start_min), s, e)} onPieces={resizePieces} onEmptyClick={(m) => setSel({ kind: 'free', start: m, end: Math.min(1440, m + 60) })} nowMin={timeline.now_minutes} />
        </div>

        <div className="dp-side">
          {unfinishedPast.length > 0 && (
            <div className="card flex flex-wrap items-center justify-between gap-2 notice">
              <small>
                <b>{unfinishedPast.length} task(s) were not finished.</b> Bring them to today and Lakshya will find the time.
              </small>
              <button type="button" className="btn s" onClick={() => rollToToday(unfinishedPast)}>
                Move to today
              </button>
            </div>
          )}

          {timeline.overload_warning && !isPastDay && (
            <div className="alert flex flex-wrap items-center justify-between gap-2 text-sm font-semibold">
              <span>This day is tight. Choose which tasks to keep or move.</span>
              <button type="button" className="btn s" onClick={askWhichTasks}>
                Choose tasks
              </button>
            </div>
          )}

          {routineData && (
            <details className="card" open={!Object.values(routineData.profiles || {}).some((x) => x.saved)}>
              <summary className="font-bold cursor-pointer text-sm">My daily routine: wake-up, sleep, meals, bath, college times</summary>
              <div className="mt-3">
                <RoutineEditor profiles={routineData.profiles} toast={toast} onSaved={load} />
              </div>
            </details>
          )}

          {(() => {
            const end = sel?.kind === 'task' ? spanOf(sel.id)?.e : sel?.kind === 'info' ? sel.block.end_min : sel?.kind === 'free' ? sel.end : null
            if (dateStr >= today && !(end != null && end <= lockMin())) return null
            const t = sel?.kind === 'task' ? dayTasks.find((x) => x.id === sel.id) : null
            return (
              <div className="card grid gap-2">
                <b>{t?.title || sel?.block?.title || 'This time is over'}</b>
                <small className="mut">Finished time is view-only.</small>
                {t && !isPastDay && (
                  <button type="button" className="btn s g" onClick={() => checkin(t.id, t.status === 'done' ? 'pending' : 'done')}>
                    {t.status === 'done' ? 'Undo done' : 'Mark done'}
                  </button>
                )}
                {sel && (
                  <button type="button" className="btn s g" onClick={() => setSel(null)}>
                    Close
                  </button>
                )}
              </div>
            )
          })() || (
              <WheelPanel
                timeline={timeline}
                tasks={dayTasks}
                sel={sel}
                setSel={setSel}
                dateStr={dateStr}
                today={today}
                onMove={moveTaskOnWheel}
                onRoutineResize={resizeRoutine}
                onAdd={addTaskOnWheel}
                onRelease={releaseTask}
                onDone={(id) => checkin(id, 'done')}
                onUndone={(id) => checkin(id, 'pending')}
                onExtend={extendTask}
                onTomorrow={postponeTask}
                onUndo={undoWheelMove}
                canUndo={!!lastMove}
                onEdit={editTask}
                onDelete={deleteTask}
                blockOps={blockOps}
              />
            )}

          {pullable.length > 0 && (
            <div className="card grid gap-2" style={{ borderLeft: '6px solid var(--ok)' }}>
              <small>
                <b>You have {fmtMin(maxFree)} free.</b> Want to get ahead?
              </small>
              {pullable.map((t) => (
                <div key={t.id} className="flex items-center justify-between gap-2">
                  <small className="truncate">
                    {t.title} · {fmtMin(t.minutes)}
                  </small>
                  <button type="button" className="btn s g shrink-0" onClick={() => pullToToday(t.id, t.title)}>
                    Do it today
                  </button>
                </div>
              ))}
            </div>
          )}

          {/* Plan list */}
          <div className="card grid gap-2">
            <div className="flex items-center justify-between gap-2">
              <b className="text-sm">{dateStr === today ? "Today's plan" : `Plan for ${relDay(dateStr, today)}`}</b>
              <span className="flex flex-wrap gap-1.5">
                {!isPastDay && dayTasks.length > 0 && (
                  <span className="flex items-center gap-1.5">
                    <input type="time" className="w-auto" value={fromTime || (dateStr === today && timeline?.now_minutes != null ? hhmmOf(timeline.now_minutes) : '')} onChange={(e) => setFromTime(e.target.value)} title="Tasks that are not done are planned again from this time" aria-label="Re-plan from this time" />
                    <button type="button" className="btn s g" disabled={busy === 'replan'} onClick={rescheduleFrom} title="Plan the rest of the day again from this time">
                      {busy === 'replan' ? 'Planning...' : 'Re-plan from here'}
                    </button>
                  </span>
                )}
                {!isPastDay && dayTasks.length > 0 && (
                  <button type="button" className="btn s g" onClick={askWhichTasks} title="Choose which tasks to keep today, move, shorten, or skip">
                    Reschedule
                  </button>
                )}
                {!isPastDay && (
                  <>
                    <button type="button" className="btn s g" onClick={() => clearTasks(false)} disabled={!dayTasks.length}>
                      Clear day
                    </button>
                    <button type="button" className="btn s g" onClick={() => clearTasks(true)}>
                      Clear all days
                    </button>
                    <button type="button" className="btn s g" onClick={() => setSel({ kind: 'add' })}>
                      ＋ Add
                    </button>
                  </>
                )}
              </span>
            </div>
            {!dayTasks.length && !otherBlocks.length && !timeline.unplaced_tasks.length && <small className="mut">Nothing scheduled yet.</small>}
            {[...dayTasks.map((t) => ({ ...t, isTask: true })), ...otherBlocks.map((b) => ({ id: `b${b.start_min}`, title: b.title, start: b.start_min, startH: b.start_hhmm, endH: b.end_hhmm, minutes: b.duration_min, blk: b, isTask: false }))]
              .sort((a, b) => a.start - b.start)
              .map((t) => {
                const done = t.status === 'done'
                const active = t.isTask && sel?.kind === 'task' && sel.id === t.id
                const live = nowM != null && nowM >= t.start && nowM < (t.end ?? t.start + t.minutes)
                return (
                  <div
                    key={t.id}
                    className="flex items-center gap-2 rounded-xl border-2 px-2.5 py-2 cursor-pointer"
                    style={{ borderColor: active ? 'var(--bd)' : 'var(--ln)', borderLeft: `7px solid ${t.isTask ? blockColor(t.blk) : (LAYER[t.blk.layer]?.color || 'var(--ln)')}`, background: 'var(--pa)', opacity: done ? 0.55 : 1 }}
                    onClick={() => setSel(t.isTask ? { kind: 'task', id: t.id } : { kind: 'info', block: t.blk })}
                    onMouseEnter={(ev) => setRowTip({ x: ev.clientX, y: ev.clientY, data: { ...tipOf(t.blk), title: t.title, time: `${t.startH} – ${t.endH}`, dur: fmtMin(t.minutes), tag: done ? 'Done' : tipOf(t.blk).tag } })}
                    onMouseMove={(ev) => setRowTip((r) => (r ? { ...r, x: ev.clientX, y: ev.clientY } : r))}
                    onMouseLeave={() => setRowTip(null)}
                  >
                    {t.isTask && !isPastDay ? (
                      <button
                        type="button"
                        aria-label={done ? 'Mark not done' : 'Mark done'}
                        className="shrink-0 grid place-items-center rounded-full border-2 border-[var(--bd)]"
                        style={{ width: 22, height: 22, background: done ? 'var(--ok)' : 'transparent', color: '#fff', fontSize: 12, fontWeight: 900 }}
                        onClick={(e) => {
                          e.stopPropagation()
                          checkin(t.id, done ? 'pending' : 'done')
                        }}
                      >
                        {done ? '✓' : ''}
                      </button>
                    ) : (
                      <span className="shrink-0" style={{ width: 22 }} />
                    )}
                    <div className="min-w-0 flex-1">
                      <b className={`text-sm block truncate ${done ? 'line-through' : ''}`}>{t.title}</b>
                      <small className="mut">
                        {t.startH} – {t.endH} · {fmtMin(t.minutes)}
                        {live ? ' · now' : ''}
                        {t.blk?.continued_from_prev_day ? ' · continued from yesterday' : ''}
                        {t.blk?.continues_past_midnight && t.blk?.continues_until_hhmm ? ` · continues till ${t.blk.continues_until_hhmm}` : ''}
                        {t.source === 'ai_break' ? ' · class break' : t.source === 'ai' ? ' · AI' : ''}
                      </small>
                    </div>
                  </div>
                )
              })}
            {timeline.unplaced_tasks.length > 0 && (
              <div className="p-2.5 rounded-xl border-2 border-dashed border-[var(--bad)] text-sm grid gap-1.5">
                <b>{timeline.unplaced_tasks.length} did not fit {dateStr === today ? 'today' : 'this day'}</b>
                {timeline.unplaced_tasks.map((t) => (
                  <div key={`${t.id}-${t.duration_minutes}`} className="flex items-center justify-between gap-2">
                    <small className="mut truncate">
                      {t.title} · {fmtMin(t.duration_minutes)}
                    </small>
                    {!isPastDay && (
                      <button type="button" className="btn s g shrink-0" onClick={() => postponeTask(t.id)}>
                        Tomorrow
                      </button>
                    )}
                  </div>
                ))}
                {!isPastDay && timeline.unplaced_tasks.length > 1 && (
                  <button type="button" className="btn s justify-self-start" onClick={postponeAllUnfit}>
                    Move all to tomorrow
                  </button>
                )}
              </div>
            )}
          </div>

          <AiPlanner today={today} toast={toast} onChanged={load} />

          <details className="card">
            <summary className="font-bold cursor-pointer text-sm">Tell Lakshya what changed</summary>
            <div className="grid gap-3 mt-3">
              <div className="grid gap-3">
                <small className="mut">Busy, holiday, class extended, unwell... type it or say it, with timings. Lakshya will reschedule around it.</small>

                <div className="grid gap-2">
                  <textarea rows={3} value={say} onChange={(e) => setSay(e.target.value)} placeholder='e.g. "I am busy tomorrow 2 to 6, and DBMS class got extended till 5 pm today"' />
                  <div className="flex flex-wrap gap-2 items-center">
                    <button
                      type="button"
                      className={`btn s ${listening ? '' : 'g'}`}
                      onClick={startListening}
                      title={SR ? 'Speak' : 'Voice is not supported in this browser'}
                    >
                      {listening ? '● Listening... tap to stop' : <><Icon name="mic" /> Speak</>}
                    </button>
                    <select className="w-auto text-sm" value={lang} onChange={(e) => setLang(e.target.value)} disabled={listening} aria-label="Speaking language">
                      {LANGS.map(([code, name]) => (
                        <option key={code} value={code}>
                          {name}
                        </option>
                      ))}
                    </select>
                    <button type="button" className="btn s ml-auto" disabled={busy === 'interpret' || say.trim().length < 3} onClick={() => understand()}>
                      {busy === 'interpret' ? 'Understanding...' : 'Understand'}
                    </button>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {EXAMPLES.map((ex) => (
                      <button key={ex} type="button" className="clean-chip cursor-pointer" onClick={() => setSay(ex)}>
                        {ex}
                      </button>
                    ))}
                  </div>
                </div>

                {commands && (
                  <div className="grid gap-2 pt-3 border-t border-dashed border-[var(--ln)]">
                    <b className="text-sm">Tasks I will update</b>
                    {commands.map((c, i) => (
                      <div key={`${c.task_id}-${c.action}`} className="flex items-center justify-between gap-2 rounded-xl border-2 border-[var(--ln)] p-2.5 bg-[var(--bg)] text-sm">
                        <span>{commandLabel(c)}</span>
                        <button type="button" className="btn s g" aria-label="Remove" onClick={() => setCommands(commands.length > 1 ? commands.filter((_, k) => k !== i) : null)}>
                          <Icon name="x" size={14} />
                        </button>
                      </div>
                    ))}
                    <button type="button" className="btn s" disabled={busy === 'cmd'} onClick={applyCommands}>
                      {busy === 'cmd' ? 'Updating...' : 'Do this'}
                    </button>
                  </div>
                )}

                {changes && (
                  <div className="grid gap-3 pt-3 border-t border-dashed border-[var(--ln)]">
                    <div className="flex items-center justify-between">
                      <b className="text-sm">Here is what I understood</b>
                      <small className="mut">{source === 'ai' ? 'AI-read' : 'Quick-read'} · edit if needed</small>
                    </div>

                    {changes.map((c, i) => (
                      <div key={i} className="grid gap-2 rounded-xl border-2 border-[var(--ln)] p-3 bg-[var(--bg)]">
                        <div className="grid grid-cols-[1fr_auto] gap-2">
                          <select value={c.type} onChange={(e) => editChange(i, { type: e.target.value })}>
                            {TYPES.map(([v, l]) => (
                              <option key={v} value={v}>
                                {l}
                              </option>
                            ))}
                          </select>
                          <button type="button" className="btn s g" onClick={() => { setChanges(changes.filter((_, k) => k !== i)); setPreview(null) }} aria-label="Remove">
                            <Icon name="x" size={14} />
                          </button>
                        </div>
                        <input type="text" value={c.title} onChange={(e) => editChange(i, { title: e.target.value })} />
                        <div className="grid grid-cols-2 gap-2">
                          <label className="text-xs font-semibold">
                            From
                            <input type="date" value={c.start_date} onChange={(e) => editChange(i, { start_date: e.target.value, end_date: e.target.value > c.end_date ? e.target.value : c.end_date })} />
                          </label>
                          <label className="text-xs font-semibold">
                            To
                            <input type="date" min={c.start_date} value={c.end_date} onChange={(e) => editChange(i, { end_date: e.target.value })} />
                          </label>
                        </div>
                        {c.type !== 'holiday' && (
                          <div className="grid grid-cols-2 gap-2">
                            <label className="text-xs font-semibold">
                              {c.type === 'class_extended' ? 'Normally ends' : 'Start'}
                              <input type="time" value={c.start_time || ''} onChange={(e) => editChange(i, { start_time: e.target.value || null })} />
                            </label>
                            <label className="text-xs font-semibold">
                              {c.type === 'class_extended' ? 'Now ends' : 'End'}
                              <input type="time" value={c.end_time || ''} onChange={(e) => editChange(i, { end_time: e.target.value || null })} />
                            </label>
                          </div>
                        )}
                      </div>
                    ))}

                    <div className="flex flex-wrap gap-2">
                      <button type="button" className="btn s g" onClick={addManual}>
                        + Add another
                      </button>
                      <button type="button" className="btn s ml-auto" disabled={!changes.length || busy === 'preview'} onClick={runPreview}>
                        {busy === 'preview' ? 'Checking...' : 'See what changes'}
                      </button>
                    </div>

                    {preview && (
                      <div className="grid gap-3 rounded-xl border-2 border-[var(--bd)] p-3 bg-[var(--pa)]">
                        <b className="text-sm">{preview.why_changed}</b>

                        {preview.day_impacts.length > 0 && (
                          <div className="grid gap-1">
                            <small className="font-bold uppercase tracking-wide mut">Free time</small>
                            {preview.day_impacts.map((d) => (
                              <div key={d.date} className="flex justify-between text-sm gap-2">
                                <span>{shortDay(d.date)}</span>
                                <span>
                                  {fmtMin(d.free_before)} → <b>{fmtMin(d.free_after)}</b>
                                  {d.classes_before && !d.classes_after ? ' · no classes' : ''}
                                </span>
                              </div>
                            ))}
                          </div>
                        )}

                        {preview.moved_tasks.filter((m) => m.moved).length > 0 && (
                          <div className="grid gap-1">
                            <small className="font-bold uppercase tracking-wide mut">Study tasks moved</small>
                            {preview.moved_tasks
                              .filter((m) => m.moved)
                              .slice(0, 8)
                              .map((m, i) => (
                                <div key={i} className="flex justify-between text-sm gap-2">
                                  <span className="truncate">{m.title}</span>
                                  <span className="shrink-0 mut">
                                    {shortDay(m.from_date)} → <b>{shortDay(m.to_date)}</b> {m.start_time}
                                  </span>
                                </div>
                              ))}
                          </div>
                        )}

                        {preview.unfit_tasks.length > 0 && (
                          <div className="text-sm" style={{ color: 'var(--bad)' }}>
                            {preview.unfit_tasks.length} task(s) cannot fit before their deadline: {preview.unfit_tasks.map((t) => t.title).join(', ')}
                          </div>
                        )}

                        {(preview.candidate_tasks || []).length > 0 && (
                          <div className="grid gap-1.5 pt-2 border-t border-dashed border-[var(--ln)]">
                            <small className="font-bold uppercase tracking-wide mut">Which tasks should stay or move?</small>
                            {preview.candidate_tasks.slice(0, 8).map((ct) => {
                              const role = previewChoices.keep.includes(ct.id) ? 'keep' : previewChoices.move.includes(ct.id) ? 'move' : previewChoices.skip.includes(ct.id) ? 'skip' : 'auto'
                              return (
                                <div key={ct.id} className="flex items-center justify-between gap-2 text-xs">
                                  <span className="truncate font-semibold">{ct.title} ({shortDay(ct.scheduled_date)})</span>
                                  <select className="w-auto text-xs" value={role} onChange={(e) => setPreviewTaskRole(ct.id, e.target.value)} aria-label={`Action for ${ct.title}`}>
                                    <option value="auto">Auto</option>
                                    <option value="keep">Keep on {shortDay(ct.scheduled_date)}</option>
                                    <option value="move">Move to another day</option>
                                    <option value="skip">Skip</option>
                                  </select>
                                </div>
                              )
                            })}
                          </div>
                        )}

                        {!preview.day_impacts.length && !preview.moved_tasks.some((m) => m.moved) && (
                          <small className="mut">Nothing in your plan is affected.</small>
                        )}

                        <div className="flex gap-2 justify-end">
                          <button type="button" className="btn s g" onClick={() => setPreview(null)}>
                            Back
                          </button>
                          <button type="button" className="btn s" disabled={busy === 'apply'} onClick={apply}>
                            {busy === 'apply' ? 'Applying...' : 'Apply and reschedule'}
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                )}

                <button type="button" className="text-xs font-bold underline justify-self-start" onClick={undoLast}>
                  Undo last change
                </button>
              </div>


            </div>
          </details>

          <details className="card">
            <summary className="font-bold cursor-pointer text-sm">My courses &amp; projects ({targets.length})</summary>
            <div className="grid gap-3 mt-3">
              <div className="grid gap-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <small className="mut">Connect courses &amp; projects with a finish-by deadline and daily hours, then prepare your daily plan.</small>
                  <div className="flex flex-wrap gap-1.5">
                    <Link className="btn s g" to="/courses">Browse courses ↗</Link>
                    <Link className="btn s g" to="/projects">Browse projects ↗</Link>
                    {targets.length > 0 && (
                      <button type="button" className="btn s" disabled={busy === 'prepare'} onClick={preparePlanFromTargets}>
                        {busy === 'prepare' ? 'Preparing...' : 'Prepare daily plan'}
                      </button>
                    )}
                  </div>
                </div>
                {!targets.length && <p className="mut text-sm mb-0">Nothing connected yet. Pick a course or project above, or add one below.</p>}
                {targets.map((tg) => (
                  <div key={tg.id} className="clean-row">
                    <div className="flex-1 min-w-[140px]">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="clean-chip">{tg.target_type === 'project' ? 'Project' : tg.target_type === 'course' ? 'Course' : 'Skill'}</span>
                        <b className="text-sm">{tg.title}</b>
                      </div>
                      <small className="mut block mt-0.5">
                        {tg.hours_per_day ? `${tg.hours_per_day} h/day · ` : ''}
                        {tg.hard_deadline ? `Finish by ${shortDay(tg.hard_deadline)}${tg.deadline_time ? ` ${tg.deadline_time}` : ''} · ` : ''}
                        {tg.feasibility.summary}
                      </small>
                    </div>
                    <span className={`clean-chip ${tg.feasibility.status === 'Feasible' ? 'ok' : tg.feasibility.status === 'Tight' ? 'warn' : 'bad'}`}>{tg.feasibility.status}</span>
                    <button type="button" className="btn s g" onClick={() => removeTarget(tg.id)} aria-label={`Remove ${tg.title}`}>
                      <Icon name="x" size={14} />
                    </button>
                  </div>
                ))}
                <form className="grid gap-2 pt-3 border-t border-dashed border-[var(--ln)]" onSubmit={addTarget}>
                  <div className="grid sm:grid-cols-[120px_1fr] gap-2">
                    <select value={targetForm.target_type} onChange={(e) => setTargetForm({ ...targetForm, target_type: e.target.value })} aria-label="Type">
                      <option value="course">Course</option>
                      <option value="project">Project</option>
                      <option value="skill">Skill</option>
                    </select>
                    <input type="text" required placeholder="Course or project title (e.g. FastAPI Backend Project)" value={targetForm.title} onChange={(e) => setTargetForm({ ...targetForm, title: e.target.value })} />
                  </div>
                  <div className="grid sm:grid-cols-2 gap-2">
                    <label className="text-xs font-semibold">
                      By what date will you finish it?
                      <input type="date" min={today} required value={targetForm.hard_deadline} onChange={(e) => setTargetForm({ ...targetForm, hard_deadline: e.target.value })} />
                    </label>
                    <label className="text-xs font-semibold">
                      By what time? (optional)
                      <input type="time" value={targetForm.deadline_time} onChange={(e) => setTargetForm({ ...targetForm, deadline_time: e.target.value })} />
                    </label>
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <label className="text-xs font-semibold">
                      Hours per day
                      <input type="number" min="0.5" max="10" step="0.5" required value={targetForm.hours_per_day} onChange={(e) => setTargetForm({ ...targetForm, hours_per_day: e.target.value })} />
                    </label>
                    <label className="text-xs font-semibold">
                      Total hours needed
                      <input type="number" min="1" required value={targetForm.total_hours_needed} onChange={(e) => setTargetForm({ ...targetForm, total_hours_needed: e.target.value })} />
                    </label>
                  </div>
                  <button className="btn s" disabled={busy === 'target'}>{busy === 'target' ? 'Preparing daily plan...' : 'Add & prepare daily plan'}</button>
                </form>
              </div>

            </div>
          </details>
        </div>
      </div>

      {rowTip && <TipCard tip={rowTip.data} x={rowTip.x} y={rowTip.y} />}

      <Modal open={routineModal} onClose={() => setRoutineModal(false)} title="Study limits, alarms and class timetable">
        {routineData && (
          <div className="grid gap-4">
            <small className="mut">Wake-up, sleep, meals, bath and college times are on the Daily plan page itself, under "My daily routine".</small>
            <AlarmSettingsCard />
            <hr className="border-[var(--ln)]" />
            <div className="grid sm:grid-cols-2 gap-3 text-sm">
              <label className="font-semibold">
                Max study hours per day
                <input type="number" step="0.5" value={routineData.study_preferences.max_study_hours_per_day} onChange={(e) => savePrefs({ max_study_hours_per_day: Number(e.target.value) })} />
              </label>
              <label className="font-semibold">
                Buffer reserved (min)
                <input type="number" value={routineData.study_preferences.buffer_minutes} onChange={(e) => savePrefs({ buffer_minutes: Number(e.target.value) })} />
              </label>
            </div>
            <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
              <input type="checkbox" className="w-auto" checked={routineData.study_preferences.minimum_plan_mode} onChange={(e) => savePrefs({ minimum_plan_mode: e.target.checked })} />
              Minimum plan mode (at most 2 hours of study a day)
            </label>
            <div>
              <b className="text-sm block mb-1">Upload weekly class timetable (photo, PDF, Word, Excel or CSV)</b>
              <TimetableUpload onSaved={load} label="Upload / scan timetable" />
            </div>
            <div>
              <b className="text-sm block mb-1">Weekly classes ({routineData.timetable_slots.length})</b>
              <form className="flex flex-wrap items-center gap-2 mb-2 text-xs" onSubmit={addSlot}>
                <select value={slotForm.day_of_week} onChange={(e) => setSlotForm({ ...slotForm, day_of_week: e.target.value })} style={{ width: 'auto' }}>
                  {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d, i) => (
                    <option key={d} value={i}>
                      {d}
                    </option>
                  ))}
                </select>
                <input type="time" value={slotForm.start_time} onChange={(e) => setSlotForm({ ...slotForm, start_time: e.target.value })} style={{ width: 104 }} />
                <input type="time" value={slotForm.end_time} onChange={(e) => setSlotForm({ ...slotForm, end_time: e.target.value })} style={{ width: 104 }} />
                <input type="text" style={{ flex: '1 1 140px', minWidth: 0 }} placeholder="Class (e.g. DBMS)" value={slotForm.label} onChange={(e) => setSlotForm({ ...slotForm, label: e.target.value })} />
                <button className="btn s">Add</button>
              </form>
              <div className="grid gap-1 max-h-40 overflow-auto text-xs">
                {routineData.timetable_slots.map((s) => (
                  <div key={s.id} className="p-1.5 border border-[var(--ln)] rounded flex items-center justify-between gap-2">
                    <span>
                      {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'][s.day_of_week]} · {s.start_time}-{s.end_time} · {s.label}
                    </span>
                    <button type="button" className="btn s g" onClick={() => removeSlot(s.id)} aria-label={`Remove ${s.label}`}>
                      Remove
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </Modal>

      <Modal open={!!adaptivePrompt} onClose={() => setAdaptivePrompt(null)} title="Which tasks should we keep or reschedule?">
        {adaptivePrompt && (
          <div className="grid gap-3">
            <div className="p-2.5 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] text-sm">
              <b>{adaptivePrompt.reason}</b>
              <small className="block mut mt-1">Pick what to do with each task, then apply. You can always undo.</small>
            </div>
            <div className="grid gap-2 max-h-[52vh] overflow-auto pr-1">
              {adaptivePrompt.tasks.map((t) => {
                const c = taskChoices[t.id] || { action: 'keep', to_date: addDays(adaptivePrompt.date_str, 1), duration_minutes: 30 }
                const patchChoice = (patch) => setTaskChoices((prev) => ({ ...prev, [t.id]: { ...c, ...patch } }))
                return (
                  <div key={t.id} className="p-2.5 rounded-xl border-2 border-[var(--ln)] bg-[var(--pa)] grid gap-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="min-w-0">
                        <b className="text-sm block truncate">{t.title}</b>
                        <small className="mut">
                          {fmtMin(t.duration_minutes)}
                          {t.current_slot ? ` · ${t.current_slot}` : ' · does not fit today'}
                          {t.hard_deadline ? ` · due ${shortDay(t.hard_deadline)}` : ''}
                          {t.is_newly_changed ? ' · just changed' : ''}
                        </small>
                      </div>
                      <span className={`clean-chip ${t.fits_today ? 'ok' : 'bad'}`}>
                        {t.fits_today ? 'Fits today' : 'Needs space'}
                      </span>
                    </div>
                    <div className="flex flex-wrap items-center gap-2 text-xs">
                      <select className="w-auto text-xs" value={c.action} onChange={(e) => patchChoice({ action: e.target.value })} aria-label={`Decision for ${t.title}`}>
                        <option value="keep">Keep on {relDay(adaptivePrompt.date_str, today)}</option>
                        <option value="move_best_day">Move to best free day ({t.suggested_date ? shortDay(t.suggested_date) : 'auto'})</option>
                        <option value="move_date">Move to specific day</option>
                        <option value="shorten">Shorten duration</option>
                        <option value="skip">Skip task</option>
                      </select>
                      {c.action === 'move_date' && (
                        <input type="date" value={c.to_date || addDays(adaptivePrompt.date_str, 1)} min={today} onChange={(e) => patchChoice({ to_date: e.target.value })} style={{ width: 140 }} />
                      )}
                      {c.action === 'shorten' && (
                        <label className="flex items-center gap-1">
                          New min:
                          <input type="number" min="15" max={t.duration_minutes} step="5" value={c.duration_minutes || 30} onChange={(e) => patchChoice({ duration_minutes: e.target.value })} style={{ width: 68 }} />
                        </label>
                      )}
                    </div>
                  </div>
                )
              })}
            </div>
            <div className="flex flex-wrap justify-end gap-2">
              <button type="button" className="btn s g" onClick={() => setAdaptivePrompt(null)}>
                Leave as is
              </button>
              <button type="button" className="btn s" disabled={busy === 'adaptive'} onClick={applyAdaptiveChoices}>
                {busy === 'adaptive' ? 'Rescheduling...' : 'Apply choices & reschedule'}
              </button>
            </div>
          </div>
        )}
      </Modal>

    </div>
  )
}

/* ---------- Controls under the day wheel: edit the selected task's time, add a task, release to auto ---------- */
const KIND_OPTIONS = [
  ['academic', 'Study'],
  ['career', 'Career'],
  ['learning', 'Self-learning'],
]

function WheelPanel({ timeline, tasks, sel, setSel, dateStr, today, onMove, onRoutineResize, onAdd, onRelease, onDone, onUndone, onExtend, onTomorrow, onUndo, canUndo, onEdit, onDelete, blockOps }) {
  const nowM = timeline.now_minutes
  const pending = tasks.filter((t) => t.status !== 'done')
  // with nothing selected, focus on what is happening now or what comes next
  const auto = dateStr < today ? null : nowM != null ? pending.find((t) => nowM >= t.start && nowM < t.end) || pending.find((t) => t.start >= nowM) || null : pending[0] || null
  const autoTag = auto && nowM != null && nowM >= auto.start && nowM < auto.end ? 'Happening now' : 'Up next'
  const focusId = sel?.kind === 'task' ? sel.id : !sel && auto ? auto.id : null
  const task = focusId ? tasks.find((t) => t.id === focusId) : null
  const block = focusId ? timeline.blocks.find((b) => b.task_id === focusId) : null

  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [title, setTitle] = useState('')
  const [kind, setKind] = useState('academic')
  const [customMin, setCustomMin] = useState('')
  const [side, setSide] = useState('end') // which end of the task the +/- buttons change
  const [editing, setEditing] = useState(false) // renaming the selected task
  const [eTitle, setETitle] = useState('')
  const [eKind, setEKind] = useState('academic')
  const [eMin, setEMin] = useState('')
  const [eDate, setEDate] = useState('')
  const [lTitle, setLTitle] = useState('') // renaming a busy block
  // add by text or voice
  const [say, setSay] = useState('')
  const [lang, setLang] = useState('en-IN')
  const [listening, setListening] = useState(false)
  const [parsing, setParsing] = useState(false)
  const [heard, setHeard] = useState('') // what was understood, or what is still missing
  const [taskDate, setTaskDate] = useState(dateStr)
  const [rFrom, setRFrom] = useState('')
  const [rTo, setRTo] = useState('')
  // the real (unclipped) block behind a tap on sleep, bath, a meal or free time
  const infoB = sel?.kind === 'info' ? [...timeline.blocks, ...(timeline.fill_blocks || [])].find((x) => x.layer === sel.block.layer && x.title === sel.block.title && x.start_min === (sel.block.key0 ?? sel.block.start_min)) || sel.block : null
  const infoEdit = infoB ? routineEditOf(infoB) : null
  useEffect(() => {
    if (infoB) {
      setRFrom(hhmmOf(Math.min(1439, infoB.start_min)))
      setRTo(hhmmOf(Math.min(1439, infoB.end_min)))
      setLTitle(String(infoB.title || '').replace(/^(Life event|Low-energy \/ Unwell): /, ''))
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [infoB?.layer, infoB?.title, infoB?.start_min, infoB?.end_min])
  const recRef = useRef(null)
  useEffect(() => () => recRef.current?.stop?.(), [])
  useEffect(() => setEditing(false), [focusId])

  const defaultStart = () => {
    if (dateStr === today && nowM != null) return Math.min(1380, Math.ceil((nowM + 5) / 15) * 15)
    return 9 * 60
  }

  useEffect(() => {
    if (block) {
      setFrom(block.start_hhmm)
      setTo(block.end_hhmm)
    } else if (sel?.kind === 'free') {
      setTaskDate(dateStr)
      setHeard('')
      setFrom(hhmmOf(sel.start))
      setTo(hhmmOf(Math.min(sel.end, sel.start + 90)))
      setTitle('')
    } else if (sel?.kind === 'add') {
      setTaskDate(dateStr)
      setHeard('')
      const s0 = defaultStart()
      setFrom(hhmmOf(s0))
      setTo(hhmmOf(Math.min(1440, s0 + 60)))
      setTitle('')
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sel?.kind, sel?.id, sel?.start, focusId, block?.start_min, block?.end_min])

  // first free stretch after this task that is long enough for all of it
  const laterSlot = (() => {
    if (!task) return null
    const occupied = timeline.blocks
      .filter((b) => b.layer !== 'L0_free' && b.layer !== 'L2_latenight' && !b.non_blocking)
      .map((b) => [b.start_min, b.end_min])
      .sort((a, b) => a[0] - b[0])
    const startBound = Math.max(task.end, nowM ?? 0)
    const endBound = timeline.routine_saved ? 1440 : 1320
    let cur = ceil5(startBound)
    for (const [os, oe] of occupied) {
      if (oe <= cur) continue
      if (os - cur >= task.minutes) return { s: cur, e: cur + task.minutes }
      cur = Math.max(cur, ceil5(oe))
    }
    if (endBound - cur >= task.minutes) return { s: cur, e: cur + task.minutes }
    return null
  })()

  const timeRow = (
    <div className="grid grid-cols-2 gap-2">
      <label className="text-xs font-semibold">
        From
        <input type="time" value={from} onChange={(e) => setFrom(e.target.value)} />
      </label>
      <label className="text-xs font-semibold">
        To
        <input type="time" value={to} onChange={(e) => setTo(e.target.value)} />
      </label>
    </div>
  )

  const listen = () => {
    if (!SR) {
      setHeard('Voice input is not supported in this browser. Type it instead (Chrome or Edge work best).')
      return
    }
    if (listening) {
      recRef.current?.stop()
      return
    }
    const rec = new SR()
    rec.lang = lang
    rec.interimResults = true
    rec.continuous = false
    let finalText = ''
    rec.onresult = (ev) => {
      let interim = ''
      for (let i = ev.resultIndex; i < ev.results.length; i++) {
        const t = ev.results[i][0].transcript
        if (ev.results[i].isFinal) finalText += `${t} `
        else interim += t
      }
      setSay((finalText + interim).trim())
    }
    rec.onerror = (ev) => {
      setListening(false)
      setHeard(ev.error === 'not-allowed' ? 'Microphone permission is blocked. Allow it in the browser, or type instead.' : 'Could not hear that. Try again or type.')
    }
    rec.onend = () => {
      setListening(false)
      if (finalText.trim()) understandTask(finalText.trim())
    }
    recRef.current = rec
    setSay('')
    setHeard('')
    setListening(true)
    rec.start()
  }

  // Reads the sentence into the form below. Nothing is added until the student presses Add.
  const understandTask = async (text = say) => {
    if (text.trim().length < 2) return
    setParsing(true)
    setHeard('')
    try {
      const r = await api('/api/student/planning/planner/add-task/parse', { method: 'POST', body: { text } })
      setTitle(r.title || '')
      setKind(r.kind || 'academic')
      if (r.date) setTaskDate(r.date)
      if (r.start_time) {
        const e = r.end_time || hhmmOf(Math.min(1440, toMin(r.start_time) + (r.duration_minutes || 60)))
        setFrom(r.start_time)
        setTo(e)
        setHeard('Check the details below, then press Add.')
      } else {
        setHeard('I did not hear a time. Pick From and To below, then press Add.')
      }
    } catch (ex) {
      setHeard(ex.message)
    } finally {
      setParsing(false)
    }
  }

  const addForm = (
    <div className="grid gap-2">
      <div className="grid gap-1.5 p-2 rounded-xl border-2 border-dashed border-[var(--ln)]">
        <small className="font-bold mut">Say it or type it, in any of 6 languages</small>
        <div className="flex flex-wrap items-center gap-1.5">
          <input
            type="text"
            style={{ flex: '1 1 180px' }}
            placeholder='e.g. "DBMS revision tomorrow 4 to 6 pm"'
            value={say}
            onChange={(e) => setSay(e.target.value)}
            onKeyDown={(e) => e.key === 'Enter' && understandTask()}
          />
          <button type="button" className={`btn s ${listening ? '' : 'g'}`} onClick={listen} title={SR ? 'Speak' : 'Voice is not supported in this browser'}>
            {listening ? '● Listening... tap to stop' : <><Icon name="mic" /> Speak</>}
          </button>
          <select className="w-auto text-sm" value={lang} onChange={(e) => setLang(e.target.value)} disabled={listening} aria-label="Speaking language">
            {LANGS.map(([code, name]) => (
              <option key={code} value={code}>
                {name}
              </option>
            ))}
          </select>
          <button type="button" className="btn s" disabled={parsing || say.trim().length < 2} onClick={() => understandTask()}>
            {parsing ? 'Reading...' : 'Fill the form'}
          </button>
        </div>
        {heard && <small className="mut">{heard}</small>}
      </div>
      <div className="grid sm:grid-cols-[1fr_auto] gap-2">
        <input type="text" placeholder="What will you do? (e.g. DBMS revision)" value={title} onChange={(e) => setTitle(e.target.value)} />
        <select value={kind} onChange={(e) => setKind(e.target.value)} style={{ width: 'auto' }}>
          {KIND_OPTIONS.map(([k, l]) => (
            <option key={k} value={k}>
              {l}
            </option>
          ))}
        </select>
      </div>
      <label className="text-xs font-semibold">
        Day
        <input type="date" value={taskDate} onChange={(e) => setTaskDate(e.target.value)} />
      </label>
      {timeRow}
      {from && to && toMin(to) <= toMin(from) && isValidWindow(from, to) && (
        <small className="mut">Crosses midnight: continues 00:00 – {to} tomorrow (up to bedtime).</small>
      )}
      <button type="button" className="btn" disabled={!title.trim() || !isValidWindow(from, to)} onClick={() => { onAdd({ title: title.trim(), kind, start: toMin(from), end: toMin(to), date: taskDate }); setSay(''); setHeard('') }}>
        Add, {from || '--:--'} to {to || '--:--'}
      </button>
      <small className="mut">Other tasks move around it: later if they were in the way, earlier if there is room.</small>
    </div>
  )

  let body
  let actions = null // edit / delete buttons for a tapped sleep, meal, class, busy block...
  let accent = 'var(--ln)'

  if (task && block) {
    accent = blockColor(block)
    const done = task.status === 'done'
    const tag = sel?.kind === 'task' ? 'Selected' : autoTag
    body = (
      <div className="grid gap-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <small className="font-bold uppercase tracking-wide mut">{done ? 'Done' : tag}</small>
            <b className="block text-base">{task.title}</b>
            <small className="mut">
              {block.start_hhmm} – {task.endH} · {fmtMin(task.minutes)}
              {task.fixed ? ' · set by you' : ' · timed by Lakshya'}
              {block.continued_from_prev_day ? ' · continued from yesterday' : ''}
              {block.continues_past_midnight && block.continues_until_hhmm ? ` · continues till ${block.continues_until_hhmm} tomorrow` : ''}
              {block.task_source === 'ai_break' ? ' · skill in your class break' : block.task_source === 'ai' ? ' · planned by AI' : ''}
            </small>
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            {canUndo && (
              <button type="button" className="btn s g" onClick={onUndo}>
                ↶ Undo move
              </button>
            )}
            <button
              type="button"
              className="btn s g"
              onClick={() => {
                setETitle(task.title)
                setEKind(block.task_kind || 'academic')
                setEMin(String(task.minutes))
                setEDate(dateStr)
                setEditing((v) => !v)
              }}
            >
              ✎ Edit
            </button>
            <button type="button" className="btn s r" onClick={() => onDelete(task.id, task.title)}>
              Delete
            </button>
          </div>
        </div>

        {editing && (
          <div className="grid gap-2 p-2.5 rounded-xl border-2" style={{ borderColor: accent }}>
            <div className="grid sm:grid-cols-[1fr_auto] gap-2">
              <input type="text" value={eTitle} maxLength={220} onChange={(e) => setETitle(e.target.value)} placeholder="Task name" aria-label="Task name" />
              <select value={eKind} onChange={(e) => setEKind(e.target.value)} style={{ width: 'auto' }} aria-label="Kind of task">
                {KIND_OPTIONS.map(([k, l]) => (
                  <option key={k} value={k}>
                    {l}
                  </option>
                ))}
              </select>
            </div>
            <div className="flex flex-wrap items-end gap-2">
              <label className="font-semibold text-xs">
                Length (min)
                <input type="number" min="5" max="720" step="5" value={eMin} onChange={(e) => setEMin(e.target.value)} style={{ width: 96 }} />
              </label>
              <label className="font-semibold text-xs">
                Day
                <input type="date" value={eDate} onChange={(e) => setEDate(e.target.value)} style={{ width: 150 }} />
              </label>
            </div>
            <div className="flex flex-wrap gap-1.5">
              <button
                type="button"
                className="btn s"
                disabled={
                  !eTitle.trim() ||
                  !(Number(eMin) >= 5) ||
                  !eDate ||
                  (eTitle.trim() === task.title && eKind === (block.task_kind || 'academic') && Number(eMin) === task.minutes && eDate === dateStr)
                }
                onClick={() => {
                  const patch = { title: eTitle.trim(), kind: eKind }
                  if (Number(eMin) !== task.minutes) patch.duration_minutes = Math.round(Number(eMin))
                  if (eDate !== dateStr) patch.scheduled_date = eDate
                  onEdit(task.id, patch)
                  setEditing(false)
                }}
              >
                Save
              </button>
              <button type="button" className="btn s g" onClick={() => setEditing(false)}>
                Cancel
              </button>
            </div>
            <small className="mut">To change the time of day, drag it on the wheel or use the buttons below. Choosing another day lets Lakshya find the time there.</small>
          </div>
        )}

        {done ? (
          <div>
            <button type="button" className="btn s g" onClick={() => onUndone(task.id)}>
              Not actually done? Undo
            </button>
          </div>
        ) : (
          <>
            <button type="button" className="btn" onClick={() => onDone(task.id)}>
              ✓ Done{nowM != null && dateStr === today && nowM < task.end ? ' (next task starts now)' : ''}
            </button>

            <div className="grid gap-1.5">
              <small className="font-bold mut">Need a different amount of time? ({fmtMin(task.minutes)} now, {block.start_hhmm} – {task.endH})</small>
              <div className="flex flex-wrap items-center gap-1.5">
                <div className="inline-flex rounded-xl border border-[var(--ln)] overflow-hidden" role="group" aria-label="Which end to change">
                  {[['start', 'Start'], ['end', 'End']].map(([k, l]) => (
                    <button key={k} type="button" className="px-3 py-1 text-xs font-bold" style={side === k ? { background: accent, color: '#fff' } : { background: 'transparent', color: 'var(--ink)' }} onClick={() => setSide(k)}>
                      {l}
                    </button>
                  ))}
                </div>
                <small className="mut">{side === 'start' ? '+ starts earlier, − starts later' : '+ ends later, − ends earlier'}. Other tasks move with it.</small>
              </div>
              <div className="flex flex-wrap gap-1.5">
                {[-30, -15, -5].map((m) => (
                  <button key={m} type="button" className="btn s g" disabled={task.minutes + m < 5} onClick={() => onExtend(task.id, m, side)}>
                    − {-m} min
                  </button>
                ))}
                {[5, 15, 30, 60].map((m) => (
                  <button key={m} type="button" className="btn s g" onClick={() => onExtend(task.id, m, side)}>
                    + {m === 60 ? '1 hour' : `${m} min`}
                  </button>
                ))}
              </div>
              <div className="flex flex-wrap items-center gap-1.5">
                <input
                  type="number"
                  min="1"
                  max="240"
                  step="5"
                  placeholder="min"
                  value={customMin}
                  onChange={(e) => setCustomMin(e.target.value)}
                  style={{ width: 80 }}
                  aria-label="Custom minutes"
                />
                <button type="button" className="btn s g" disabled={!(Number(customMin) >= 1)} onClick={() => { onExtend(task.id, -Math.min(240, Math.floor(Number(customMin))), side); setCustomMin('') }}>
                  Reduce
                </button>
                <button type="button" className="btn s" disabled={!(Number(customMin) >= 1)} onClick={() => { onExtend(task.id, Math.min(240, Math.floor(Number(customMin))), side); setCustomMin('') }}>
                  Extend
                </button>
              </div>
            </div>

            <div className="grid gap-1.5">
              <small className="font-bold mut">Cannot make this time?</small>
              <div className="flex flex-wrap gap-1.5">
                {laterSlot ? (
                  <button type="button" className="btn s g" onClick={() => onMove(task.id, laterSlot.s, laterSlot.e)}>
                    Later today, {hhmmOf(laterSlot.s)}
                  </button>
                ) : (
                  <button type="button" className="btn s g" disabled>
                    No room later today
                  </button>
                )}
                <button type="button" className="btn s g" onClick={() => onTomorrow(task.id)}>
                  Postpone to tomorrow
                </button>
              </div>
            </div>

            <details>
              <summary className="text-xs font-bold cursor-pointer">Set exact time</summary>
              <div className="grid gap-2 mt-2">
                {timeRow}
                <div className="flex flex-wrap gap-1.5">
                  <button type="button" className="btn s" disabled={!isValidWindow(from, to)} onClick={() => onMove(task.id, toMin(from), toMin(to))}>
                    Set this time
                  </button>
                  {task.fixed && (
                    <button type="button" className="btn s g" onClick={() => onRelease(task.id)}>
                      Let Lakshya time it
                    </button>
                  )}
                </div>
                <small className="mut">You can also drag the task on the wheel, or pull either handle to stretch it. Everything else shifts around it.</small>
              </div>
            </details>
          </>
        )}
      </div>
    )
  } else if (sel?.kind === 'free') {
    accent = '#2563eb'
    body = (
      <div className="grid gap-2">
        <b>Add a task at {hhmmOf(sel.start)}</b>
        {addForm}
      </div>
    )
  } else if (sel?.kind === 'add') {
    accent = '#2563eb'
    body = (
      <div className="grid gap-2">
        <b>Add a task at a time you choose</b>
        {addForm}
      </div>
    )
  } else if (sel?.kind === 'info') {
    accent = blockColor(sel.block)
    const ib = infoB
    const routineLike = ['L1_sleep', 'L2_routine', 'L3_travel', 'L2_latenight'].includes(ib.layer)
    const alwaysOk = ib.layer === 'L2_routine' && ['Bath & get ready', 'Breakfast', 'Lunch', 'Evening snacks', 'Dinner', 'Free time'].includes(ib.title)
    if (routineLike) {
      actions = (
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="btn s r" onClick={() => blockOps.remove(ib, 'day')}>
            Delete for {dateStr === today ? 'today' : 'this day'}
          </button>
          {alwaysOk && (
            <button type="button" className="btn s r" onClick={() => blockOps.remove(ib, 'always')}>
              Delete from my routine
            </button>
          )}
        </div>
      )
    } else if (ib.layer === 'L4_classes') {
      actions = (
        <div className="flex flex-wrap gap-1.5">
          <button type="button" className="btn s r" onClick={() => blockOps.cancelClass(ib)}>
            Skip this class {dateStr === today ? 'today' : 'on this day'}
          </button>
        </div>
      )
    } else if (ib.layer === 'L6_life' && ib.life_event_id) {
      actions = (
        <div className="grid gap-2 p-2.5 rounded-xl border-2" style={{ borderColor: accent }}>
          <input type="text" value={lTitle} maxLength={200} onChange={(e) => setLTitle(e.target.value)} aria-label="Name" />
          <div className="flex flex-wrap items-end gap-2 text-sm">
            <label className="font-semibold text-xs">
              From
              <input type="time" value={rFrom} onChange={(e) => setRFrom(e.target.value)} style={{ width: 120 }} />
            </label>
            <label className="font-semibold text-xs">
              To
              <input type="time" value={rTo} onChange={(e) => setRTo(e.target.value)} style={{ width: 120 }} />
            </label>
            <button type="button" className="btn s" disabled={!lTitle.trim() || !rFrom || !rTo || toMin(rTo) <= toMin(rFrom)} onClick={() => blockOps.editLife(ib.life_event_id, { title: lTitle.trim(), start_time: rFrom, end_time: rTo })}>
              Save
            </button>
            <button type="button" className="btn s r" onClick={() => blockOps.deleteLife(ib)}>
              Delete
            </button>
          </div>
        </div>
      )
    } else if (ib.layer === 'L5_calendar' && ib.event_id) {
      actions =
        ib.event_scope === 'student' ? (
          <div className="flex flex-wrap gap-1.5">
            <button type="button" className="btn s r" onClick={() => blockOps.deleteEvent(ib)}>
              Delete from my calendar
            </button>
          </div>
        ) : (
          <small className="mut">This comes from your college calendar, so only your college can change it. You can add your own event instead.</small>
        )
    }
    if (ib.filler) {
      actions = (
        <div className="grid gap-1.5">
          <small className="mut">
            {ib.fill_kind === 'break' ? `${ib.why}.` : `${ib.why}. Suggested by Lakshya: keep it, change its time, or put something else here.`}
          </small>
          <div className="flex flex-wrap gap-1.5">
            {ib.fill_kind !== 'break' && (
              <button type="button" className="btn s" onClick={() => onRoutineResize(ib, ib.start_min, ib.end_min)}>
                Keep as my task
              </button>
            )}
            <button type="button" className="btn s g" onClick={() => setSel({ kind: 'free', start: ib.start_min, end: ib.end_min })}>
              Put something else here
            </button>
          </div>
        </div>
      )
    }
    body = (
      <div className="grid gap-2">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="min-w-0">
            <b className="block">{ib.title}</b>
            <small className="mut">
              {ib.start_hhmm} – {ib.end_hhmm} · {fmtMin(ib.duration_min)}
            </small>
          </div>
        </div>
        {actions}
        {infoEdit && (
          <>
            {['start', 'end'].filter((k) => infoEdit[k]).map((k) => (
              <div key={k} className="flex flex-wrap items-center gap-1.5">
                <small className="font-bold mut">{k === 'start' ? 'Start' : 'End'}</small>
                {[-15, -5, 5, 15, 30].map((m) => {
                  // + always makes the block longer, from whichever end
                  const from = k === 'start' ? Math.max(0, ib.start_min - m) : ib.start_min
                  const to = k === 'end' ? Math.min(ib.end_min >= 1440 ? 1440 : 1439, ib.end_min + m) : ib.end_min
                  return (
                    <button key={m} type="button" className="btn s g" disabled={to - from < 5 || (from === ib.start_min && to === ib.end_min)} onClick={() => onRoutineResize(ib, from, to)}>
                      {m > 0 ? '+' : '−'} {Math.abs(m)} min
                    </button>
                  )
                })}
              </div>
            ))}
            <div className="flex flex-wrap items-end gap-2 text-sm">
              {infoEdit.start && (
                <label className="font-semibold text-xs">
                  {ib.layer === 'L1_sleep' ? 'Bedtime' : ib.layer === 'L3_travel' ? 'Leave at' : 'From'}
                  <input type="time" value={rFrom} onChange={(e) => setRFrom(e.target.value)} style={{ width: 120 }} />
                </label>
              )}
              {infoEdit.end && (
                <label className="font-semibold text-xs">
                  {ib.layer === 'L1_sleep' ? 'Wake-up' : ib.layer === 'L3_travel' ? 'Arrive at' : 'To'}
                  <input type="time" value={rTo} onChange={(e) => setRTo(e.target.value)} style={{ width: 120 }} />
                </label>
              )}
              <button
                type="button"
                className="btn s"
                onClick={() => onRoutineResize(ib, infoEdit.start ? toMin(rFrom) : ib.start_min, infoEdit.end ? toMin(rTo) : ib.end_min)}
              >
                Set this time
              </button>
            </div>
            <small className="mut">Drag the handle on the wheel to make it shorter or longer. This changes only {dateStr === today ? 'today' : 'this day'}{ib.layer === 'L4_classes' ? ', your weekly timetable stays the same' : ''}. Study tasks move around it.</small>
          </>
        )}
      </div>
    )
  } else {
    body = (
      <div className="flex flex-wrap items-center justify-between gap-2">
        <small className="mut">{dateStr < today ? 'Tap a task on the wheel to see it.' : 'Nothing planned. Tap anywhere on the wheel, or use Add task, to put something at a time you choose.'}</small>
        <button type="button" className="btn s" onClick={() => setSel({ kind: 'add' })}>
          ＋ Add task
        </button>
      </div>
    )
  }

  return (
    <div className="card" style={{ borderLeft: `8px solid ${accent}` }}>
      {body}
      {(timeline.hidden_items || []).length > 0 && (
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <small className="font-bold mut">Removed for {dateStr === today ? 'today' : 'this day'}:</small>
          {timeline.hidden_items.map((t) => (
            <button key={t} type="button" className="btn s g" onClick={() => blockOps.restore(t)}>
              ↶ Put back {t}
            </button>
          ))}
        </div>
      )}
      {sel && (
        <div className="mt-2 flex gap-2 justify-end">
          <button type="button" className="btn s g" onClick={() => setSel(null)}>
            Close
          </button>
        </div>
      )}
    </div>
  )
}