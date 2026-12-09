import { useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { Modal } from '../ui'
import { useApp } from '../context/AppContext'
import { starKey, toggleStar, useStarKeys, useStarredList } from '../stars'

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
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [added, setAdded] = useState({})
  const [filterMode, setFilterMode] = useState('all') // all | starred
  const [planItem, setPlanItem] = useState(null)
  const [planForm, setPlanForm] = useState({
    hard_deadline: '',
    deadline_time: '20:00',
    hours_per_day: 1.5,
    total_hours_needed: 12,
  })
  const [planBusy, setPlanBusy] = useState(false)
  const [planResult, setPlanResult] = useState(null)
  const [projSubjects, setProjSubjects] = useState([])
  const [connectingId, setConnectingId] = useState(null)
  const timer = useRef(null)
  const reqId = useRef(0)

  const canStar = kind === 'course' || kind === 'project'
  const starKeys = useStarKeys()
  const { items: starredList, refreshList: refreshStarred } = useStarredList(canStar ? kind : 'course')

  useEffect(() => {
    if (!user || kind !== 'project') return
    api('/api/student/academic/project-subjects')
      .then((res) => setProjSubjects(res?.subjects || []))
      .catch(() => {})
  }, [user, kind])

  const focusKey = focusSkills.join(',')
  const load = async (k = kind) => {
    const my = ++reqId.current
    try {
      const q = new URLSearchParams({ kind: k })
      if (goalId) q.set('goal_id', String(goalId))
      if (focusKey) q.set('focus_skills', focusKey)
      const res = await api(`/api/student/opportunities?${q.toString()}`)
      if (my === reqId.current) setData(res) // a slower answer for a page/filter we already left must not overwrite this list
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

  const openPlanModal = (it) => {
    const defaultDate = new Date(Date.now() + 14 * 86400000).toISOString().slice(0, 10)
    setPlanItem(it)
    setPlanResult(null)
    setPlanForm({
      hard_deadline: defaultDate,
      deadline_time: '20:00',
      hours_per_day: 1.5,
      total_hours_needed: Math.max(2, Math.round(it.hours || 12)),
    })
  }

  const submitPlanModal = async (e) => {
    e.preventDefault()
    if (!planItem) return
    setPlanBusy(true)
    try {
      const res = await api('/api/student/planning/targets', {
        method: 'POST',
        body: {
          title: planItem.title.slice(0, 120),
          target_type: kind === 'project' ? 'project' : 'course',
          ref_id: planItem.id || null,
          mode: 'hours_per_day',
          value: Number(planForm.hours_per_day) || 1.5,
          hours_per_day: Number(planForm.hours_per_day) || 1.5,
          total_hours_needed: Math.max(1, Number(planForm.total_hours_needed) || 10),
          hard_deadline: planForm.hard_deadline || null,
          deadline_time: planForm.deadline_time || null,
          prepare_plan: true,
        },
      })
      setAdded((a) => ({ ...a, [planItem.id]: true }))
      setPlanResult(res)
      toast('Added & Daily Plan updated!')
    } catch (ex) {
      toast(ex.message)
    } finally {
      setPlanBusy(false)
    }
  }

  const handleToggleStar = async (it) => {
    const rk = starKey(kind, it.id || 0, it.title)
    try {
      const on = await toggleStar({
        item_type: kind,
        ref_key: rk,
        title: it.title,
        payload: {
          id: it.id,
          title: it.title,
          provider: it.provider,
          level: it.level,
          duration: it.duration,
          hours: it.hours,
          url: it.url,
          description: it.description,
          skills: it.skills || [],
        },
      })
      refreshStarred()
      toast(on ? `Starred ${kind}!` : 'Removed star')
    } catch (ex) {
      toast(ex.message)
    }
  }

  const continueToProjectSubject = async (it, targetSub = null) => {
    setConnectingId(it.id || it.title)
    try {
      const url = targetSub
        ? `/api/student/academic/subjects/${targetSub.id}/connect-project`
        : '/api/student/academic/project-subjects/connect'
      const res = await api(url, {
        method: 'POST',
        body: {
          title: it.title,
          description: it.description || '',
          problem_statement: it.description || it.title,
          skills: it.skills || [],
          domain: it.provider || '',
          custom: false,
        },
      })
      toast(`Connected to ${res.subject_code} · ${res.subject_name}`)
      navigate(`/study?subject=${res.subject_id}`)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setConnectingId(null)
    }
  }

  if (!user) return <div className="card">Sign in to see this list.</div>

  const visibleItems =
    filterMode === 'starred' && canStar
      ? (data?.items || []).filter((it) => Boolean(starKeys[starKey(kind, it.id || 0, it.title)]))
      : data?.items || []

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
        <div className="flex flex-wrap items-center gap-2">
          {canStar && (
            <div className="flex gap-1">
              <button type="button" className={`btn s ${filterMode === 'all' ? '' : 'g'}`} onClick={() => setFilterMode('all')}>
                All
              </button>
              <button type="button" className={`btn s ${filterMode === 'starred' ? '' : 'g'}`} onClick={() => setFilterMode('starred')}>
                ★ Starred ({starredList.length})
              </button>
            </div>
          )}
          <button type="button" className="btn s" disabled={busy || data?.refreshing} onClick={refresh}>
            {busy || data?.refreshing ? 'Refreshing...' : `Refresh ${TITLE[kind].toLowerCase()}`}
          </button>
        </div>
      </div>

      {canStar && starredList.length > 0 && (
        <div className="card grid gap-2">
          <div className="flex items-center justify-between gap-2">
            <b className="text-sm">★ Starred {TITLE[kind]} ({starredList.length})</b>
            <small className="mut">Saved locally for instant access</small>
          </div>
          <div className="grid md:grid-cols-2 gap-2">
            {starredList.slice(0, 6).map((st) => {
              const p = st.payload || {}
              return (
                <div key={st.ref_key} className="clean-row items-start">
                  <div className="flex-1 min-w-0">
                    <b className="text-sm block truncate">{st.title}</b>
                    {p.provider && <small className="mut block">{p.provider}{p.duration ? ` · ${p.duration}` : ''}</small>}
                    <div className="flex flex-wrap gap-1.5 mt-1.5">
                      {/^https?:/.test(p.url || '') && (
                        <a className="btn s" href={p.url} target="_blank" rel="noopener noreferrer">
                          Open ↗
                        </a>
                      )}
                      <button type="button" className="btn s g" onClick={() => openPlanModal({ ...p, title: st.title, id: p.id || st.id })}>
                        Plan daily
                      </button>
                      {kind === 'project' && projSubjects.length > 0 && (
                        <button
                          type="button"
                          className="btn s g"
                          disabled={connectingId === (p.id || st.title)}
                          onClick={() => continueToProjectSubject({ ...p, title: st.title }, projSubjects[0])}
                        >
                          Continue to {projSubjects[0].project_kind === 'mini' ? 'Mini' : 'Major'} Project →
                        </button>
                      )}
                      <button type="button" className="btn s g" onClick={() => handleToggleStar({ ...p, title: st.title, id: p.id || 0 })}>
                        ★ Unstar
                      </button>
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {!data && <div className="card">Loading...</div>}

      {data && !data.items.length && (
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

      {data && data.items.length > 0 && data.count < data.target && (
        <small className="mut px-1">
          Showing {data.count} of {data.target}. {data.refreshing ? 'Finding more right now, they appear here as soon as they are found.' : kind === 'project' ? 'More ideas are added every hour.' : 'We only list real items whose link opens, so a short list means the rest are still being found.'}
        </small>
      )}

      <div className="grid md:grid-cols-2 gap-3">
        {visibleItems.map((it) => {
          const isStarred = canStar && Boolean(starKeys[starKey(kind, it.id || 0, it.title)])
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
              {canStar && (
                <button
                  type="button"
                  className={`btn s ${isStarred ? '' : 'g'}`}
                  title={isStarred ? 'Unstar' : 'Star for quick access'}
                  onClick={() => handleToggleStar(it)}
                >
                  {isStarred ? '★ Starred' : '☆ Star'}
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
              {kind !== 'internship' && (
                <button type="button" className="btn s g" onClick={() => openPlanModal(it)}>
                  {added[it.id] ? 'Update Daily Plan ✓' : 'Connect to Daily Plan'}
                </button>
              )}
              {kind === 'project' && projSubjects.map((ps) => (
                <button
                  key={ps.id}
                  type="button"
                  className="btn s"
                  disabled={connectingId === (it.id || it.title)}
                  onClick={() => continueToProjectSubject(it, ps)}
                >
                  Continue to {ps.project_kind === 'mini' ? 'Mini Project' : 'Major Project'} (Sem {ps.semester}) →
                </button>
              ))}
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

      <Modal open={!!planItem} onClose={() => setPlanItem(null)} title={planItem ? `Connect "${planItem.title}" to Daily Plan` : ''}>
        {planItem && (
          <form className="grid gap-3" onSubmit={submitPlanModal}>
            <small className="mut">Tell Lakshya when you want to finish it and how many hours a day you can spend. Your daily schedule will be prepared right away.</small>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs font-semibold">
                Finish by date
                <input type="date" required value={planForm.hard_deadline} onChange={(e) => setPlanForm({ ...planForm, hard_deadline: e.target.value })} />
              </label>
              <label className="text-xs font-semibold">
                Target finish time
                <input type="time" value={planForm.deadline_time} onChange={(e) => setPlanForm({ ...planForm, deadline_time: e.target.value })} />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-xs font-semibold">
                Hours per day
                <input type="number" step="0.5" min="0.5" max="10" required value={planForm.hours_per_day} onChange={(e) => setPlanForm({ ...planForm, hours_per_day: e.target.value })} />
              </label>
              <label className="text-xs font-semibold">
                Total hours needed
                <input type="number" min="1" max="300" required value={planForm.total_hours_needed} onChange={(e) => setPlanForm({ ...planForm, total_hours_needed: e.target.value })} />
              </label>
            </div>
            <div className="flex flex-wrap gap-2">
              <button className="btn s" disabled={planBusy}>
                {planBusy ? 'Preparing daily plan...' : 'Save & prepare daily plan'}
              </button>
              <button type="button" className="btn s g" onClick={() => setPlanItem(null)}>
                Close
              </button>
            </div>
            {planResult && (
              <div className="p-3 rounded border border-[var(--ok)] bg-[var(--ok-bg,transparent)] grid gap-2 text-sm">
                <b>Daily plan updated!</b>
                <span>{planResult.plan_summary || planResult.why_changed || 'Scheduled into your upcoming free slots.'}</span>
                {planResult.adaptive_prompt?.needed && (
                  <small className="text-[var(--warn)]">Today looks tight — open Daily Plan to choose which tasks to keep or move.</small>
                )}
                <div>
                  <button type="button" className="btn s" onClick={() => navigate('/day')}>
                    Open Daily Plan →
                  </button>
                </div>
              </div>
            )}
          </form>
        )}
      </Modal>
    </div>
  )
}
