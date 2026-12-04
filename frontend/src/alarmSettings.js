/** Alarm preferences (saved in this browser) and small helpers shared by the alarm manager and the settings card. */

const KEY = 'lakshya-alarm-settings'
export const ALARM_DEFAULTS = { enabled: true, lead: 5, sound: true, speak: true, tasks: true, classes: true, routine: true }

export function getAlarmSettings() {
  try {
    return { ...ALARM_DEFAULTS, ...JSON.parse(localStorage.getItem(KEY) || '{}') }
  } catch {
    return { ...ALARM_DEFAULTS }
  }
}

export function setAlarmSettings(patch) {
  const next = { ...getAlarmSettings(), ...patch }
  try {
    localStorage.setItem(KEY, JSON.stringify(next))
  } catch {
    /* private mode: keep working with defaults */
  }
  window.dispatchEvent(new Event('lakshya:alarm-settings'))
  return next
}

/** Current date and seconds-since-midnight in IST (the planner works in IST whatever the device clock says). */
export function istNow() {
  const f = new Intl.DateTimeFormat('en-GB', {
    timeZone: 'Asia/Kolkata', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  })
  const p = Object.fromEntries(f.formatToParts(new Date()).map((x) => [x.type, x.value]))
  return { date: `${p.year}-${p.month}-${p.day}`, sec: Number(p.hour) * 3600 + Number(p.minute) * 60 + Number(p.second) }
}

/** Tell the alarm manager and the day plan that the plan changed, so alarms re-read it straight away. */
export const planChanged = () => window.dispatchEvent(new Event('lakshya:plan-changed'))

/* ---------- sound ---------- */
let ctx = null
let ringTimer = null

export function unlockAudio() {
  try {
    ctx = ctx || new (window.AudioContext || window.webkitAudioContext)()
    if (ctx.state === 'suspended') ctx.resume()
  } catch {
    /* no audio support */
  }
}

function beep(freq, dur) {
  if (!ctx) return
  const o = ctx.createOscillator()
  const g = ctx.createGain()
  o.type = 'sine'
  o.frequency.value = freq
  g.gain.setValueAtTime(0.0001, ctx.currentTime)
  g.gain.exponentialRampToValueAtTime(0.4, ctx.currentTime + 0.02)
  g.gain.exponentialRampToValueAtTime(0.0001, ctx.currentTime + dur)
  o.connect(g).connect(ctx.destination)
  o.start()
  o.stop(ctx.currentTime + dur + 0.05)
}

export function stopRing() {
  if (ringTimer) clearInterval(ringTimer)
  ringTimer = null
}

/** Three beeps every two seconds, for up to 40 seconds or until stopRing(). */
export function startRing() {
  stopRing()
  unlockAudio()
  let n = 0
  const burst = () => [0, 250, 500].forEach((d) => setTimeout(() => beep(880, 0.18), d))
  burst()
  ringTimer = setInterval(() => {
    n += 1
    if (n >= 20) stopRing()
    else burst()
  }, 2000)
}

export function speak(text) {
  try {
    if (!('speechSynthesis' in window)) return
    window.speechSynthesis.cancel()
    window.speechSynthesis.speak(new SpeechSynthesisUtterance(text))
  } catch {
    /* ignore */
  }
}
