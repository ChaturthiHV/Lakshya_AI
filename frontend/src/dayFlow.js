// Same algorithm as backend/app/services/day_flow.py (used for the live drag preview): change both together.
const TOUCH = 5

const forward = (start, dur, walls) => walls.reduce((s, [a, b]) => (s < b && a < s + dur ? b : s), start)
const backward = (end, dur, walls) => walls.reduceRight((e, [a, b]) => (e - dur < b && a < e ? a : e), end)

export function reflow(items, key, newS, newE, wallList, floor = 0) {
  const walls = [...wallList].sort((x, y) => x[0] - y[0] || x[1] - y[1])
  const [oldS, oldE] = items[key]
  const dur = newE - newS
  const moving = dur === oldE - oldS && newS !== oldS
  const pivot = moving ? newS + newE : oldS + oldE
  const others = Object.keys(items).filter((k) => k !== key).sort((a, b) => items[a][0] - items[b][0] || items[a][1] - items[b][1])
  // a block that ends at midnight has nothing after it: everything else is preponed
  const after = others.filter((k) => items[k][0] + items[k][1] >= pivot && newE < 1440)
  const before = others.filter((k) => !after.includes(k)).reverse()

  const want = { ...items }
  if (newE < oldE && !moving) {
    let edge = oldE
    let cursor = newE
    for (const k of after) {
      const [s, e] = items[k]
      // upcoming tasks come all the way up to it; meals and travel only follow when back to back
      const task = /^\d+$/.test(k)
      if ((s - edge > TOUCH && !task) || walls.some(([w, v]) => w < s && v > cursor)) break
      const at = task ? cursor : s - (oldE - newE)
      edge = e
      want[k] = [at, at + e - s]
      cursor = at + e - s
    }
  }
  if (newS > oldS && !moving) {
    let edge = oldS
    for (const k of before) {
      const [s, e] = items[k]
      if (edge - e > TOUCH) break
      edge = s
      want[k] = [s + (newS - oldS), e + (newS - oldS)]
    }
  }

  const attempt = (s, jump) => {
    const out = { [key]: [s, s + dur] }
    let late = 0
    let early = 0
    let cur = s + dur
    for (const k of after) {
      const [a, b] = want[k]
      const d = b - a
      const first = Math.max(a, cur)
      let at = forward(first, d, walls)
      if (at !== first && !jump) {
        late = Math.max(late, first + d - Math.min(...walls.filter((w) => w[1] > first).map((w) => w[0])))
        at = first
      }
      late = Math.max(late, at + d - 1440)
      out[k] = [at, at + d]
      cur = at + d
    }
    cur = s
    for (const k of before) {
      const [a, b] = want[k]
      const d = b - a
      const first = Math.min(b, cur)
      let end = backward(first, d, walls)
      if (end !== first && !jump) {
        early = Math.max(early, Math.max(...walls.filter((w) => w[0] < first).map((w) => w[1])) - (first - d))
        end = first
      }
      early = Math.max(early, floor - (end - d))
      out[k] = [end - d, end]
      cur = end - d
    }
    return { out, late, early }
  }

  let start = newS
  for (const [a, b] of walls) if (start < b && a < start + dur) start = 2 * start + dur <= a + b ? a - dur : b
  start = Math.max(floor, Math.min(1440 - dur, start))
  for (const jump of [false, true]) {
    let s = start
    for (let i = 0; i < 8; i++) {
      const { out, late, early } = attempt(s, jump)
      if (!late && !early && forward(s, dur, walls) === s && s >= floor && s <= 1440 - dur) return out
      if (late && early) break
      s += early - late
    }
  }
  return null
}

// Same rule as _resize_day in backend/app/api/student_planning.py (stretching or shrinking one task):
// earlier tasks stay (or are preponed only if the task grew upwards into them), later tasks are pushed only as far as they must be,
// and nothing is pulled forward when a task gets shorter. Tasks that no longer fit before bedtime are left out (they go to tomorrow).
export function resizePreview(items, key, newS, newE, wallList, rest = 15, dayEnd = 1440, floor = 0) {
  const walls = [...wallList].sort((x, y) => x[0] - y[0] || x[1] - y[1])
  const [oldS, oldE] = items[key]
  const out = { [key]: [newS, newE] }
  const order = Object.keys(items).filter((k) => k !== key).sort((a, b) => items[a][0] - items[b][0])
  const before = order.filter((k) => items[k][0] < oldS)
  const after = order.filter((k) => items[k][0] >= oldS)

  let limit = newS
  let prevStart = oldS
  for (const k of before.reverse()) {
    const [a, b] = items[k]
    const dur = b - a
    let end = Math.min(b, limit - (prevStart - b >= rest ? rest : 0))
    prevStart = a
    if (end >= b) {
      limit = a
      continue
    }
    end = backward(end, dur, walls)
    if (end - dur < floor) return null
    out[k] = [end - dur, end]
    limit = end - dur
  }

  let cursor = newE
  let prevOldEnd = oldE
  let full = false
  for (const k of after) {
    const [a, b] = items[k]
    const dur = b - a
    const gap = a - prevOldEnd
    prevOldEnd = b
    const at = forward(Math.max(a, cursor + (gap >= rest ? rest : 0)), dur, walls)
    if (full || at + dur > dayEnd) {
      full = true
      continue
    }
    out[k] = [at, at + dur]
    cursor = at + dur
  }
  return out
}
