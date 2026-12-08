import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { starKey, toggleStar, useStarKeys, useStarredList } from '../stars'
import { Icon, Modal } from '../ui'

const localISO = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const addDaysISO = (s, n) => {
  const d = new Date(`${s}T00:00:00`)
  d.setDate(d.getDate() + n)
  return localISO(d)
}
const diffDaysInclusive = (fromIso, toIso) => {
  const a = new Date(`${fromIso}T00:00:00`)
  const b = new Date(`${toIso}T00:00:00`)
  return Math.max(1, Math.round((b - a) / 86400000) + 1)
}

const TITLE = { course: 'Courses', project: 'Projects', job: 'Off-campus jobs' }
const ABOUT = {
  course: 'Courses that build the skills your career goal needs.',
  project: 'Project ideas to build, recommended for your career goal and the skills you still need.',
  job: 'Real off-campus job openings for YOUR career goal, for freshers and early-career candidates.',
}

const ago = (iso) => {
  if (!iso) return 'not yet'
  const m = Math.max(0, Math.round((Date.now() - new Date(iso).getTime()) / 60000))
  if (m < 1) return 'just now'
  if (m < 60) return `${m} min ago`
  const h = Math.floor(m / 60)
  return `${h} h ${m % 60} min ago`
}

/**
 * 20 free courses / projects / internships: ONE list, picked by AI for the student's career goal AND skills together.
 * New items are added every hour on the server; every link was opened and checked there.
 * goalId / focusSkills come from the goal & skills filter on the page (empty = the student's own goals and missing skills).
 */
export function FreeOpportunities({ kind, goalId = null, focusSkills = [], onVerifyProject = null }) {
  const { user, toast } = useApp()
  const navigate = useNavigate()
  const today = localISO(new Date())
  const starType = kind === 'course' || kind === 'project' ? kind : null
  const starKeys = useStarKeys()
  const starredRows = useStarredList(starType)
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [added, setAdded] = useState({})
  const [starOnly, setStarOnly] = useState(false)
  const [projSubs, setProjSubs] = useState(null) // { semester, subjects: [...], suggested }
  const [connectingKey, setConnectingKey] = useState('')
  const [planItem, setPlanItem] = useState(null)
  const [planForm, setPlanForm] = useState({ deadline: addDaysISO(today, 14), deadlineTime: '21:00', hoursPerDay: 1.5, totalHours: 12 })
  const [planSaving, setPlanSaving] = useState(false)
  const [planResult, setPlanResult] = useState(null)
  const timer = useRef(null)
  const reqId = useRef(0)

  const focusKey = focusSkills.join(',')
  const load = async (k = kind) => {
    const my = ++reqId.current
    try {
      const q = new URLSearchParams({ kind: k })
      if (goalId) q.set('goal_id', String(goalId))
      if (focusKey) q.set('focus_skills', focusKey)
      const [res, tgs, pSubs] = await Promise.all([
        api(`/api/student/opportunities?${q.toString()}`),
        k === 'course' || k === 'project' ? api('/api/student/planning/targets').catch(() => []) : Promise.resolve([]),
        k === 'project' ? api('/api/student/academic/project-subjects').catch(() => null) : Promise.resolve(null),
      ])
      if (my === reqId.current) {
        setData(res) // a slower answer for a page/filter we already left must not overwrite this list
        if (k === 'project' && pSubs) setProjSubs(pSubs)
        if (Array.isArray(tgs) && tgs.length) {
          const map = {}
          const byTitle = new Set(tgs.map((t) => String(t.title || '').trim().toLowerCase()))
          ;(res.items || []).forEach((it) => {
            if (byTitle.has(String(it.title || '').slice(0, 120).trim().toLowerCase())) map[it.id] = true
          })
          setAdded((prev) => ({ ...prev, ...map }))
        }
      }
    } catch (ex) {
      toast(ex.message)
    }
  }

  useEffect(() => {
    if (!user) return undefined
    setData(null)
    load(kind)
    // while the server is fetching, look again every 3 s; otherwise every 5 min so the hourly update shows up by itself
    return () => {
      clearTimeout(timer.current)
      reqId.current += 1
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user, kind, goalId, focusKey])

  useEffect(() => {
    if (!data) return undefined
    timer.current = setTimeout(() => load(kind), data.refreshing ? 3000 : 300000)
    return () => clearTimeout(timer.current)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [data])

  const refresh = async () => {
    setBusy(true)
    try {
      const res = await api(`/api/student/opportunities/refresh?${new URLSearchParams({ kind, ...(goalId ? { goal_id: String(goalId) } : {}), ...(focusKey ? { focus_skills: focusKey } : {}) }).toString()}`, { method: 'POST' })
      toast(res.message)
      load(kind)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setBusy(false)
    }
  }

  const itemRefKey = (it) => starKey(starType || kind, 0, `${it.title || ''}|${it.url || it.provider || ''}`)

  const toggleItemStar = async (it) => {
    if (!starType) return
    const ref_key = itemRefKey(it)
    try {
      const nowOn = await toggleStar({
        item_type: starType,
        ref_key,
        subject_id: null,
        module_id: null,
        title: String(it.title || '').slice(0, 280),
        payload: {
          title: it.title,
          provider: it.provider || '',
          url: it.url || '',
          description: it.description || '',
          skills: it.skills || [],
          level: it.level || '',
          duration: it.duration || '',
          hours: it.hours || 0,
        },
      })
      toast(nowOn ? `Starred ${starType}. Shown in Starred ${TITLE[kind]}.` : `Removed ${starType} star`)
    } catch (ex) {
      toast(ex.message || 'Could not update star')
    }
  }

  const continueToProjectSubject = async (it, targetSub = null, suggestedKind = null) => {
    const key = `${it.title}:${targetSub?.id || suggestedKind || 'auto'}`
    setConnectingKey(key)
    try {
      const res = await api('/api/student/academic/project-subjects/connect', {
        method: 'POST',
        body: {
          subject_id: targetSub?.id || null,
          project_kind: suggestedKind || targetSub?.project_kind || null,
          title: it.title,
          description: it.description || '',
          provider: it.provider || '',
          url: it.url || '',
          skills: it.skills || [],
          level: it.level || '',
          duration: it.duration || '',
          hours: Number(it.hours || 0),
        },
      })
      toast(`Connected to ${res.subject_name} (Sem ${res.semester}). Opening subject details...`)
      navigate(`/study?subject=${res.subject_id}`)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setConnectingKey('')
    }
  }

  // Ask student for deadline (by what date/time) & daily hours, then prepare their daily plan
  const openConnectModal = (it) => {
    const estHours = Math.max(2, Math.round(it.hours || (kind === 'project' ? 18 : 12)))
    const defaultDays = Math.max(5, Math.min(30, Math.ceil(estHours / 1.5)))
    setPlanItem(it)
    setPlanResult(null)
    setPlanForm({
      deadline: addDaysISO(today, defaultDays),
      deadlineTime: '21:00',
      hoursPerDay: 1.5,
      totalHours: estHours,
    })
  }

  const submitConnectPlan = async (e) => {
    e.preventDefault()
    if (!planItem) return
    const hPerDay = Math.max(0.5, Number(planForm.hoursPerDay || 1))
    const totHours = Math.max(1, Number(planForm.totalHours || hPerDay))
    const daysSpan = diffDaysInclusive(today, planForm.deadline)
    setPlanSaving(true)
    try {
      const res = await api('/api/student/planning/targets', {
        method: 'POST',
        body: {
          title: planItem.title.slice(0, 120),
          target_type: kind === 'project' ? 'project' : 'course',
          mode: 'hours_per_day',
          value: hPerDay,
          hours_per_day: hPerDay,
          total_hours_needed: totHours,
          hard_deadline: planForm.deadline,
          deadline_time: planForm.deadlineTime || null,
          prepare_plan: true,
          plan_days: Math.min(14, Math.max(7, daysSpan)),
        },
      })
      setAdded((a) => ({ ...a, [planItem.id]: true }))
      setPlanResult(res)
      toast('Connected! Your daily plan is ready.')
    } catch (ex) {
      toast(ex.message)
    } finally {
      setPlanSaving(false)
    }
  }

  if (!user) return <div className="card">Sign in to see this list.</div>

  return (
    <div className="grid gap-4">
      <div className="card flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="mb-0">{TITLE[kind]}{data ? ` (${data.count}/${data.target})` : ''}</h3>
          <small className="mut">
            {ABOUT[kind]} New ones are added every hour
            {kind === 'project' ? '.' : ', and each link is opened and checked before you see it.'}
            {data ? ` Last updated ${ago(data.updated_at)}.` : ''}
          </small>
          {data?.focus && (data.focus.goals.length > 0 || data.focus.skills.length > 0) && (
            <small className="block mt-1">
              {data.focus.chosen_on_screen ? 'Showing: ' : 'Picked for you: '}
              <b>{data.focus.goals.join(', ') || 'your skills'}</b>
              {data.focus.skills.length > 0 && ` · ${data.focus.skills.slice(0, 6).join(', ')}`}
            </small>
          )}
          {data?.refreshing && <small className="block mt-1 font-semibold">Looking for fresh items now…</small>}
        </div>
        <button type="button" className="btn s" disabled={busy || data?.refreshing} onClick={refresh}>
          {busy || data?.refreshing ? 'Refreshing...' : `Refresh ${TITLE[kind].toLowerCase()}`}
        </button>
      </div>

      {starType && (
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={`branch-pill ${!starOnly ? 'on' : ''}`} onClick={() => setStarOnly(false)}>
            All {TITLE[kind]} {data ? `(${data.count})` : ''}
          </button>
          <button type="button" className={`branch-pill ${starOnly ? 'on' : ''}`} onClick={() => setStarOnly(true)}>
            ★ Starred {TITLE[kind]} ({starredRows.length})
          </button>
        </div>
      )}

      {starType && starredRows.length > 0 && (
        <div className="card grid gap-2.5" style={{ borderLeft: '6px solid #f59f00' }}>
          <div className="flex items-center justify-between gap-2 flex-wrap">
            <b className="text-sm">★ Starred {TITLE[kind]} ({starredRows.length}) — instant access</b>
            <small className="mut">Saved locally &amp; synced so your starred {kind}s load immediately</small>
          </div>
          <div className="grid md:grid-cols-2 gap-2">
            {starredRows.map((sr) => {
              const p = sr.payload || {}
              const item = { id: `star-${sr.id}`, title: p.title || sr.title, provider: p.provider || '', url: p.url || '', description: p.description || '', skills: p.skills || [], level: p.level || '', duration: p.duration || '', hours: p.hours || 0 }
              return (
                <div key={sr.ref_key} className="p-2.5 rounded-xl border border-[var(--ln)] bg-[var(--pa)] grid gap-1.5">
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <b className="text-sm block truncate">{item.title}</b>
                      <small className="mut">
                        {item.provider}
                        {item.level ? ` · ${item.level}` : ''}
                        {item.duration ? ` · ${item.duration}` : ''}
                      </small>
                    </div>
                    <button
                      type="button"
                      className="btn s shrink-0"
                      style={{ background: '#ffd43b', color: '#0e1a4f' }}
                      aria-label={`Unstar ${item.title}`}
                      onClick={() => toggleStar({ item_type: starType, ref_key: sr.ref_key, title: item.title, payload: p }).catch((ex) => toast(ex.message))}
                    >
                      <Icon name="star" fill /> Starred
                    </button>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {/^https?:/.test(item.url || '') && (
                      <a className="btn s" href={item.url} target="_blank" rel="noopener noreferrer">
                        Open ↗
                      </a>
                    )}
                    <button type="button" className="btn s g" onClick={() => openConnectModal(item)}>
                      Add to daily plan
                    </button>
                    {kind === 'project' && (projSubs?.subjects?.length > 0 || projSubs?.suggested) && (
                      (projSubs.subjects?.length ? projSubs.subjects : [{ id: null, name: projSubs.suggested.name, semester: projSubs.semester, project_kind: projSubs.suggested.kind }]).map((sub) => (
                        <button
                          key={sub.id || sub.name}
                          type="button"
                          className="btn s"
                          disabled={!!connectingKey}
                          onClick={() => continueToProjectSubject(item, sub.id ? sub : null, sub.project_kind)}
                        >
                          Continue to {sub.name} (Sem {sub.semester}) →
                        </button>
                      ))
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {!starOnly && !data && <div className="card">Loading...</div>}

      {!starOnly && data && !data.items.length && (
        <div className="card text-sm mut">
          {data.ai_configured
            ? data.refreshing
              ? 'The first search is running. Verified items appear here in a minute or two.'
              : kind === 'internship' || kind === 'job'
                ? 'No verified postings for your career goal yet. The AI is searching for your goal; tap Refresh if nothing appears in a minute.'
                : 'Nothing verified yet. Tap the Refresh button.'
            : 'AI search is not switched on for this server yet (GEMINI_API_KEY), so there is nothing to show.'}
        </div>
      )}

      {!starOnly && data && data.items.length > 0 && data.count < data.target && (
        <small className="mut px-1">
          Showing {data.count} of {data.target}. {data.refreshing ? 'Finding more right now, they appear here as soon as they are found.' : kind === 'project' ? 'More ideas are added every hour.' : 'We only list real items whose link opens, so a short list means the rest are still being found.'}
        </small>
      )}

      {starOnly && !starredRows.length && (
        <div className="card text-sm mut">No starred {kind}s yet. Tap ☆ Star on any {kind} below to keep it here for instant access.</div>
      )}

      {!starOnly && (
      <div className="grid md:grid-cols-2 gap-3">
        {data?.items.map((it) => {
          const rKey = starType ? itemRefKey(it) : ''
          const isStarred = starType ? rKey in starKeys : false
          return (
          <div key={it.id} className="card grid gap-2 content-start">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0">
                <b className="block">{it.title}</b>
                <small className="mut">
                  {it.provider}
                  {it.level ? ` · ${it.level}` : ''}
                  {it.duration ? ` · ${it.duration}` : ''}
                </small>
              </div>
              {starType && (
                <button
                  type="button"
                  className={`btn s ${isStarred ? '' : 'g'} shrink-0`}
                  style={isStarred ? { background: '#ffd43b', color: '#0e1a4f' } : undefined}
                  aria-pressed={isStarred}
                  aria-label={isStarred ? `Remove star from ${it.title}` : `Star ${it.title}`}
                  onClick={() => toggleItemStar(it)}
                >
                  <Icon name="star" fill={isStarred} />
                  {isStarred ? ' Starred' : ' Star'}
                </button>
              )}
            </div>
            {it.recommended && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="clean-chip ok font-semibold">★ Recommended</span>
                {it.reason && <span className="mut">{it.reason}</span>}
              </div>
            )}
            {(it.matched_goals?.length > 0 || it.matched_skills?.length > 0) && (
              <div className="flex flex-wrap gap-1.5 text-xs font-semibold">
                {it.matched_goals.map((g) => (
                  <span key={`g-${g}`} className="clean-chip ok">
                    Fits goal: {g}
                  </span>
                ))}
                {it.matched_skills.map((sk) => (
                  <span key={`s-${sk}`} className="clean-chip warn">
                    Builds: {sk}
                  </span>
                ))}
              </div>
            )}
            {it.description && <p className="text-sm mb-0">{it.description}</p>}
            {(kind === 'internship' || kind === 'job') && (
              <div className="flex flex-wrap gap-1.5 text-xs font-semibold">
                {it.location && <span className="clean-chip">{it.location}</span>}
                <span className="clean-chip">{kind === 'job' ? 'Package' : 'Stipend'}: {it.stipend || 'Not disclosed'}</span>
                {it.deadline && <span className="clean-chip warn">Apply by {it.deadline}</span>}
              </div>
            )}
            {!!it.skills.length && (
              <div className="flex flex-wrap gap-1.5">
                {it.skills.map((s) => (
                  <span key={s} className="clean-chip">
                    {s}
                  </span>
                ))}
              </div>
            )}
            <div className="flex flex-wrap items-center gap-2 mt-1">
              {/^https?:/.test(it.url || '') && (
                <a className="btn s" href={it.url} target="_blank" rel="noopener noreferrer">
                  {kind === 'course' ? 'Open course' : 'Apply'} ↗
                </a>
              )}
              {(kind === 'course' || kind === 'project') && (
                <button type="button" className="btn s g" onClick={() => openConnectModal(it)}>
                  {added[it.id] ? 'In daily plan ✓ · Re-plan' : 'Add to daily plan'}
                </button>
              )}
              {kind === 'project' && (projSubs?.subjects?.length > 0 || projSubs?.suggested) && (
                (projSubs.subjects?.length ? projSubs.subjects : [{ id: null, name: projSubs.suggested.name, semester: projSubs.semester, project_kind: projSubs.suggested.kind }]).map((sub) => {
                  const activeHere = sub.connected_project?.title === it.title
                  return activeHere ? (
                    <button key={sub.id || sub.name} type="button" className="btn s" onClick={() => navigate(`/study?subject=${sub.id}`)}>
                      ✓ In {sub.name} (Sem {sub.semester}) · Open →
                    </button>
                  ) : (
                    <button
                      key={sub.id || sub.name}
                      type="button"
                      className="btn s"
                      disabled={!!connectingKey}
                      onClick={() => continueToProjectSubject(it, sub.id ? sub : null, sub.project_kind)}
                    >
                      Continue to {sub.name} (Sem {sub.semester}) →
                    </button>
                  )
                })
              )}
              {kind === 'project' && onVerifyProject && (
                <button type="button" className="btn s g" onClick={() => onVerifyProject({ title: it.title, description: it.description, skills_covered: it.skills })}>
                  Verify &amp; upgrade skills
                </button>
              )}
              <small className="mut ml-auto">{/^https?:/.test(it.url || '') ? `Link checked ${ago(it.verified_at)}` : 'Recommended project idea'}</small>
            </div>
          </div>
          )
        })}
      </div>
      )}

      <Modal open={!!planItem} onClose={() => setPlanItem(null)} title={planItem ? `Connect ${kind === 'project' ? 'Project' : 'Course'} to Daily Plan` : ''}>
        {planItem && (
          <div className="grid gap-3">
            <div className="p-2.5 rounded-xl border border-[var(--ln)] bg-[var(--pa)]">
              <b className="text-sm block">{planItem.title}</b>
              <small className="mut">
                {planItem.provider}
                {planItem.duration ? ` · ${planItem.duration}` : ''}
                {planItem.skills?.length ? ` · ${planItem.skills.slice(0, 4).join(', ')}` : ''}
              </small>
            </div>

            {!planResult ? (
              <form className="grid gap-3" onSubmit={submitConnectPlan}>
                <div className="grid sm:grid-cols-2 gap-2.5">
                  <label className="grid gap-1 text-xs font-semibold">
                    By what date will you finish it? (Deadline)
                    <input
                      type="date"
                      required
                      min={today}
                      value={planForm.deadline}
                      onChange={(e) => setPlanForm({ ...planForm, deadline: e.target.value })}
                    />
                  </label>
                  <label className="grid gap-1 text-xs font-semibold">
                    By what time on that day?
                    <input
                      type="time"
                      value={planForm.deadlineTime}
                      onChange={(e) => setPlanForm({ ...planForm, deadlineTime: e.target.value })}
                    />
                  </label>
                </div>

                <div className="grid sm:grid-cols-2 gap-2.5">
                  <label className="grid gap-1 text-xs font-semibold">
                    Hours per day you will spend
                    <input
                      type="number"
                      required
                      min="0.5"
                      max="10"
                      step="0.5"
                      value={planForm.hoursPerDay}
                      onChange={(e) => setPlanForm({ ...planForm, hoursPerDay: e.target.value })}
                    />
                  </label>
                  <label className="grid gap-1 text-xs font-semibold">
                    Estimated total hours needed
                    <input
                      type="number"
                      required
                      min="1"
                      max="300"
                      step="0.5"
                      value={planForm.totalHours}
                      onChange={(e) => setPlanForm({ ...planForm, totalHours: e.target.value })}
                    />
                  </label>
                </div>

                <div className="flex flex-wrap gap-1.5 items-center text-xs">
                  <span className="mut font-semibold">Daily pace:</span>
                  {[0.5, 1, 1.5, 2, 3].map((h) => (
                    <button
                      key={h}
                      type="button"
                      className={`branch-pill ${Number(planForm.hoursPerDay) === h ? 'on' : ''}`}
                      onClick={() => setPlanForm({ ...planForm, hoursPerDay: h })}
                    >
                      {h} h/day
                    </button>
                  ))}
                </div>

                {(() => {
                  const daysCount = diffDaysInclusive(today, planForm.deadline || today)
                  const daily = Math.max(0.5, Number(planForm.hoursPerDay || 1))
                  const tot = Math.max(1, Number(planForm.totalHours || 1))
                  const plannedCap = Math.round(daysCount * daily * 10) / 10
                  const neededDaily = Math.ceil((tot / daysCount) * 2) / 2
                  return (
                    <div className={`p-2.5 rounded-xl border text-xs ${plannedCap < tot ? 'border-[var(--bad)] bg-[var(--pa)]' : 'border-[var(--ln)] bg-[var(--bg)]'}`}>
                      <b>
                        {daysCount} day(s) × {daily} h/day = {plannedCap} h available before {planForm.deadline}
                        {planForm.deadlineTime ? ` (${planForm.deadlineTime})` : ''}
                      </b>
                      {plannedCap < tot ? (
                        <span className="block mt-1" style={{ color: 'var(--bad)' }}>
                          That gives {plannedCap} h, short of {tot} h. Try {neededDaily} h/day or extend the deadline.
                        </span>
                      ) : (
                        <span className="block mut mt-1">Lakshya will schedule this into your daily free slots around your classes and routine.</span>
                      )}
                    </div>
                  )
                })()}

                <div className="flex flex-wrap justify-end gap-2">
                  <button type="button" className="btn s g" onClick={() => setPlanItem(null)}>
                    Cancel
                  </button>
                  <button type="submit" className="btn s" disabled={planSaving}>
                    {planSaving ? 'Preparing daily plan...' : 'Save & prepare daily plan'}
                  </button>
                </div>
              </form>
            ) : (
              <div className="grid gap-3">
                <div className="p-3 rounded-xl border-2 border-[var(--ok)] bg-[var(--pa)] grid gap-1.5 text-sm">
                  <div className="flex items-center justify-between gap-2">
                    <b>Daily plan prepared!</b>
                    {planResult.feasibility && (
                      <span className={`clean-chip ${planResult.feasibility.status === 'Feasible' ? 'ok' : planResult.feasibility.status === 'Tight' ? 'warn' : 'bad'}`}>
                        {planResult.feasibility.status}
                      </span>
                    )}
                  </div>
                  <small className="mut">{planResult.feasibility?.summary}</small>
                  {planResult.plan?.why_changed && <small>{planResult.plan.why_changed}</small>}
                  {(planResult.plan?.alerts || []).slice(0, 2).map((a, idx) => (
                    <small key={idx} className="font-semibold" style={{ color: 'var(--bad)' }}>
                      {a.message}
                    </small>
                  ))}
                </div>
                <div className="flex flex-wrap justify-end gap-2">
                  <button type="button" className="btn s g" onClick={() => setPlanItem(null)}>
                    Stay here
                  </button>
                  <button type="button" className="btn s" onClick={() => { setPlanItem(null); navigate('/day') }}>
                    Open Daily Plan →
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}
