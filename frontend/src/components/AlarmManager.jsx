import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Icon } from '../ui'
import { api } from '../api'
import { getAlarmSettings, istNow, setAlarmSettings, speak, startRing, stopRing, unlockAudio } from '../alarmSettings'

const hhmm = (m) => `${String(Math.floor(m / 60)).padStart(2, '0')}:${String(m % 60).padStart(2, '0')}`

/** Which alarm group a timeline block belongs to (null = never rings: free time, sleep-in, buffer, calendar marks). */
function groupOf(b) {
  if (b.layer?.startsWith('L7_study')) return 'tasks'
  if (b.layer === 'L3_travel' || b.layer === 'L4_classes') return 'classes'
  if (b.layer === 'L2_routine' || b.title === 'Sleep (night)') return 'routine'
  return null
}

const firedKey = (date) => `lakshya-alarms-fired-${date}`
const loadFired = (date) => {
  try {
    return new Set(JSON.parse(localStorage.getItem(firedKey(date)) || '[]'))
  } catch {
    return new Set()
  }
}
const saveFired = (date, set) => {
  try {
    localStorage.setItem(firedKey(date), JSON.stringify([...set]))
  } catch {
    /* ignore */
  }
}

/**
 * Rings for upcoming items on today's plan: study tasks, classes/travel, meals and bedtime.
 * It works while Lakshya is open in a browser tab or an installed app; a closed browser cannot ring.
 */
export function AlarmManager() {
  const navigate = useNavigate()
  const [active, setActive] = useState([])
  const tl = useRef(null)
  const fired = useRef(null)
  const snoozed = useRef([])

  const fire = (id, title, sub, spoken, route = '/day', noticeId = null) => {
    const s = getAlarmSettings()
    setActive((a) => (a.some((x) => x.id === id) ? a : [...a, { id, title, sub, spoken, route, noticeId }]))
    if (s.sound) startRing()
    if (s.speak) speak(spoken)
    try {
      if (typeof Notification !== 'undefined' && Notification.permission === 'granted') {
        const n = new Notification(title, { body: sub, tag: id, requireInteraction: true })
        n.onclick = () => {
          window.focus()
          navigate(route)
          n.close()
        }
      }
      navigator.vibrate?.([300, 150, 300])
    } catch {
      /* notifications are optional */
    }
  }

  const notices = useRef([])
  const loadNotices = async () => {
    try {
      const d = await api('/api/student/planning/notices')
      notices.current = d.notices || []
    } catch {
      /* try again on the next refresh */
    }
  }

  const loadPlan = async () => {
    try {
      tl.current = await api(`/api/student/planning/day/${istNow().date}`)
    } catch {
      /* offline or signed out: try again on the next refresh */
    }
  }

  useEffect(() => {
    // browsers only allow sound after the first tap or key press
    const unlock = () => unlockAudio()
    window.addEventListener('pointerdown', unlock, { once: true })
    window.addEventListener('keydown', unlock, { once: true })

    loadPlan()
    loadNotices()
    const refresh = setInterval(() => { loadPlan(); loadNotices() }, 180000)
    const onChange = () => loadPlan()
    const onTest = () => fire(`test-${Date.now()}`, 'Test alarm', 'This is how your alarm will look and sound.', 'This is a test alarm')
    window.addEventListener('lakshya:plan-changed', onChange)
    window.addEventListener('lakshya:test-alarm', onTest)

    const check = () => {
      const s = getAlarmSettings()
      if (!s.enabled) return
      const { date, sec } = istNow()
      if (!fired.current || fired.current.date !== date) fired.current = { date, set: loadFired(date) }
      const plan = tl.current
      if (plan && plan.date !== date) {
        loadPlan()
        return
      }
      for (const b of plan?.blocks || []) {
        const g = groupOf(b)
        if (!g || !s[g] || b.task_status === 'done') continue
        const marks = s.lead > 0 ? [['pre', b.start_min * 60 - s.lead * 60], ['start', b.start_min * 60]] : [['start', b.start_min * 60]]
        for (const [kind, at] of marks) {
          const key = `${b.start_min}|${b.title}|${kind}`
          if (sec >= at && sec < at + 120 && !fired.current.set.has(key)) {
            fired.current.set.add(key)
            saveFired(date, fired.current.set)
            if (kind === 'pre') fire(key, `${b.title} in ${s.lead} min`, `Starts at ${b.start_hhmm} · until ${b.end_hhmm}`, `${b.title} starts in ${s.lead} minutes`)
            else fire(key, `${b.title}: starting now`, `${b.start_hhmm} to ${b.end_hhmm}`, `${b.title} is starting now`)
          }
        }
      }
      // Alarm for deadlines coming up (exams, tests, submissions, placement drives) and for admin replies
      for (const n of notices.current) {
        if (n.is_read) continue
        const key = `notice|${n.id}`
        if (fired.current.set.has(key)) continue
        fired.current.set.add(key)
        saveFired(date, fired.current.set)
        fire(key, n.title, n.message, n.title, n.route || '/day', n.derived ? null : n.id)
      }
      const due = snoozed.current.filter((x) => sec >= x.at)
      if (due.length) {
        snoozed.current = snoozed.current.filter((x) => sec < x.at)
        due.forEach((x) => fire(`snooze-${x.id}-${sec}`, x.title, x.sub, x.spoken, x.route, x.noticeId))
      }
    }
    const tick = setInterval(check, 5000)
    check()

    return () => {
      clearInterval(refresh)
      clearInterval(tick)
      window.removeEventListener('lakshya:plan-changed', onChange)
      window.removeEventListener('lakshya:test-alarm', onTest)
      stopRing()
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const close = (id) => {
    const item = active.find((x) => x.id === id)
    if (item?.noticeId) api(`/api/student/planning/notices/${item.noticeId}/read`, { method: 'POST' }).catch(() => { })
    setActive((a) => {
      const rest = a.filter((x) => x.id !== id)
      if (!rest.length) stopRing()
      return rest
    })
  }

  const snooze = (a) => {
    snoozed.current.push({ id: a.id, at: istNow().sec + 300, title: a.title, sub: a.sub, spoken: a.spoken, route: a.route, noticeId: a.noticeId })
    close(a.id)
  }

  if (!active.length) return null
  return (
    <div className="fixed top-4 right-4 grid gap-3 w-[min(92vw,360px)]" style={{ zIndex: 1000 }} role="alert" aria-live="assertive">
      {active.map((a) => (
        <div key={a.id} className="card grid gap-2" style={{ border: '2px solid var(--bad)', boxShadow: '0 10px 30px rgba(0,0,0,.25)' }}>
          <div>
            <b className="block text-base"><Icon name="alarm" size={18} /> {a.title}</b>
            <small className="mut">{a.sub}</small>
          </div>
          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn s" onClick={() => close(a.id)}>
              Dismiss
            </button>
            <button type="button" className="btn s g" onClick={() => snooze(a)}>
              Snooze 5 min
            </button>
            <button
              type="button"
              className="btn s g"
              onClick={() => {
                close(a.id)
                navigate(a.route || '/day')
              }}
            >
              {a.route && a.route !== '/day' ? 'Open' : 'Open plan'}
            </button>
          </div>
        </div>
      ))}
    </div>
  )
}

/** Settings card shown on the Daily plan page. */
export function AlarmSettingsCard() {
  const [s, setS] = useState(getAlarmSettings())
  const [perm, setPerm] = useState(typeof Notification !== 'undefined' ? Notification.permission : 'unsupported')

  useEffect(() => {
    const sync = () => setS(getAlarmSettings())
    window.addEventListener('lakshya:alarm-settings', sync)
    return () => window.removeEventListener('lakshya:alarm-settings', sync)
  }, [])

  const set = (patch) => setS(setAlarmSettings(patch))
  const enableNotifications = async () => {
    try {
      setPerm(await Notification.requestPermission())
    } catch {
      setPerm('denied')
    }
  }

  return (
    <div className="card grid gap-3">
      <div className="flex items-start justify-between gap-2">
        <div>
          <h3 className="mb-0">Alarms</h3>
          <small className="mut">Rings before each task, class, meal and bedtime on your plan.</small>
        </div>
        <label className="flex items-center gap-2 text-sm font-semibold cursor-pointer">
          <input type="checkbox" className="w-auto" checked={s.enabled} onChange={(e) => set({ enabled: e.target.checked })} />
          On
        </label>
      </div>

      {s.enabled && (
        <div className="grid gap-2 text-sm">
          <label className="font-semibold">
            Warn me before it starts
            <select value={s.lead} onChange={(e) => set({ lead: Number(e.target.value) })}>
              <option value={0}>Only when it starts</option>
              <option value={2}>2 minutes before</option>
              <option value={5}>5 minutes before</option>
              <option value={10}>10 minutes before</option>
              <option value={15}>15 minutes before</option>
            </select>
          </label>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            {[['tasks', 'Study tasks'], ['classes', 'Classes and travel'], ['routine', 'Meals and bedtime']].map(([k, label]) => (
              <label key={k} className="flex items-center gap-2 cursor-pointer">
                <input type="checkbox" className="w-auto" checked={s[k]} onChange={(e) => set({ [k]: e.target.checked })} />
                {label}
              </label>
            ))}
          </div>
          <div className="flex flex-wrap gap-x-4 gap-y-1">
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" className="w-auto" checked={s.sound} onChange={(e) => set({ sound: e.target.checked })} />
              Ring sound
            </label>
            <label className="flex items-center gap-2 cursor-pointer">
              <input type="checkbox" className="w-auto" checked={s.speak} onChange={(e) => set({ speak: e.target.checked })} />
              Speak it out loud
            </label>
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <button
              type="button"
              className="btn s g"
              onClick={() => {
                unlockAudio()
                window.dispatchEvent(new Event('lakshya:test-alarm'))
              }}
            >
              Test alarm
            </button>
            {perm === 'default' && (
              <button type="button" className="btn s g" onClick={enableNotifications}>
                Allow notifications
              </button>
            )}
            {perm === 'granted' && <span className="chip ok">Notifications on</span>}
            {perm === 'denied' && <small className="mut">Notifications are blocked in the browser settings.</small>}
          </div>
          <small className="mut">Alarms ring while Lakshya is open in a browser tab or installed app. They cannot ring if the browser is closed.</small>
        </div>
      )}
    </div>
  )
}
