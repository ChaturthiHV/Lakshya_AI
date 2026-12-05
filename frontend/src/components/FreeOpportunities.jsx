import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'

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
  const [data, setData] = useState(null)
  const [busy, setBusy] = useState(false)
  const [added, setAdded] = useState({})
  const timer = useRef(null)
  const reqId = useRef(0)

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

  // A course becomes a learning target: you give nothing but the course, Lakshya picks the timings
  const addToTimetable = async (it) => {
    try {
      await api('/api/student/planning/targets', {
        method: 'POST',
        body: { title: it.title.slice(0, 120), target_type: 'skill', mode: 'finish_in_days', value: 21, total_hours_needed: Math.max(1, Math.round(it.hours || 10)), hard_deadline: null },
      })
      setAdded((a) => ({ ...a, [it.id]: true }))
      toast('Added. Lakshya will find the timings in your free time.')
    } catch (ex) {
      toast(ex.message)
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
        {data?.items.map((it) => (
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
                <button type="button" className="btn s g" disabled={added[it.id]} onClick={() => addToTimetable(it)}>
                  {added[it.id] ? 'Added to my timetable' : 'Add to my timetable'}
                </button>
              )}
              {kind === 'project' && onVerifyProject && (
                <button type="button" className="btn s g" onClick={() => onVerifyProject({ title: it.title, description: it.description, skills_covered: it.skills })}>
                  Verify &amp; upgrade skills
                </button>
              )}
              <small className="mut ml-auto">{/^https?:/.test(it.url || '') ? `Link checked ${ago(it.verified_at)}` : 'Recommended project idea'}</small>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
