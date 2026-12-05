import { useEffect, useState } from 'react'
import { useLocation } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { useVerifySkill } from '../useVerifySkill'
import { AIBox, AIStatus, Bar, Empty, GapSkills, Modal, Stat } from '../ui'

export function JobsPage() {
  const { user, toast } = useApp()
  const verifySkill = useVerifySkill()
  const location = useLocation()
  const [tab, setTab] = useState(0)
  const [drivesData, setDrivesData] = useState(null)
  const [openings, setOpenings] = useState([])
  const [coursesData, setCoursesData] = useState(null)
  const [projects, setProjects] = useState([])
  const [goalId, setGoalId] = useState(null)
  const [openBusy, setOpenBusy] = useState(false)
  const [openNote, setOpenNote] = useState('')
  const [openJd, setOpenJd] = useState(null)
  const [autoTried, setAutoTried] = useState(false)
  const [focusSkills, setFocusSkills] = useState([])
  const [courseBusy, setCourseBusy] = useState(false)
  const [projBusy, setProjBusy] = useState(false)

  const [jdTitle, setJdTitle] = useState('')
  const [jdText, setJdText] = useState('')
  const [jdResult, setJdResult] = useState(null)
  const [mockDrive, setMockDrive] = useState(null)
  const [mockAns, setMockAns] = useState('')
  const [mockFeedback, setMockFeedback] = useState(null)
  const [projCheck, setProjCheck] = useState(null)
  const [projAnswers, setProjAnswers] = useState(['', '', ''])
  const [projResult, setProjResult] = useState(null)

  const buildCareerQuery = (gId = goalId, fSkills = focusSkills, refresh = false) => {
    const params = new URLSearchParams()
    if (gId) params.set('goal_id', String(gId))
    if (fSkills.length) params.set('focus_skills', fSkills.join(','))
    if (refresh) params.set('refresh', 'true')
    const qs = params.toString()
    return qs ? `?${qs}` : ''
  }

  const load = async () => {
    if (!user) return
    const q = buildCareerQuery(goalId, focusSkills, false)
    const [dr, op, co, pr] = await Promise.all([
      api('/api/student/career/drives'),
      api(`/api/student/career/openings${goalId ? `?goal_id=${goalId}` : ''}`),
      api(`/api/student/career/courses${q}`),
      api(`/api/student/career/projects${q}`),
    ])
    setDrivesData(dr)
    setOpenings(op)
    setCoursesData(co)
    setProjects(pr)
  }

  // Load everything, then apply a career filter that another page asked for
  // (/jobs?tab=3&focus=SQL,Python&goal=2 from "Courses & projects for these gaps").
  useEffect(() => {
    if (!user) return
    ;(async () => {
      await load()
      const p = new URLSearchParams(location.search)
      const focus = (p.get('focus') || '').split(',').filter(Boolean)
      if (p.get('tab')) setTab(Number(p.get('tab')))
      if (focus.length || p.get('goal')) await applyCareerFilter(p.get('goal') ? Number(p.get('goal')) : null, focus)
    })()
  }, [user, location.search])

  // Courses and projects for exactly the skills a role is missing
  const gapNames = (missing) => [...new Set(missing.flatMap((m) => (m.any_of && m.alternatives?.length > 1 ? m.alternatives.map((a) => a.name) : [m.name])))]
  const showCoursesForGaps = async (missing, nextGoalId = null) => {
    setTab(3)
    await applyCareerFilter(nextGoalId, gapNames(missing))
  }

  // First time the Off-campus tab is opened with a short list, search automatically (once).
  useEffect(() => {
    if (user && tab === 1 && !autoTried && openings.length < 10) {
      setAutoTried(true)
      findNewOpenings()
    }
  }, [user, tab, openings.length])

  if (!user) return <Empty t="Opportunities" d="Sign in to view on-campus drives, off-campus openings, paste a JD, AI free courses & upcoming cohorts, and AI project recommendations." />

  const findNewOpenings = async () => {
    setOpenBusy(true)
    setOpenNote('')
    try {
      const res = await api(`/api/student/career/openings/refresh${goalId ? `?goal_id=${goalId}` : ''}`, { method: 'POST' })
      setOpenings(await api(`/api/student/career/openings${goalId ? `?goal_id=${goalId}` : ''}`))
      setOpenNote(
        res.failed
          ? `The AI job search could not run right now${res.error ? ` (${res.error})` : ''}. Nothing was updated, try again in a few minutes.`
          : res.goals_searched === 0
            ? 'Already checked today. New openings and interview dates are picked up every morning.'
            : `Found ${res.added} new and updated ${res.updated} opening(s).`
      )
    } catch (ex) {
      toast(ex.message)
    } finally {
      setOpenBusy(false)
    }
  }

  const prettyDay = (iso) =>
    new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

  const applyCareerFilter = async (nextGoalId, nextFocusSkills) => {
    setGoalId(nextGoalId)
    setFocusSkills(nextFocusSkills)
    setCourseBusy(true)
    setProjBusy(true)
    try {
      const q = buildCareerQuery(nextGoalId, nextFocusSkills, false)
      const [co, pr] = await Promise.all([
        api(`/api/student/career/courses${q}`),
        api(`/api/student/career/projects${q}`),
      ])
      setCoursesData(co)
      setProjects(pr)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setCourseBusy(false)
      setProjBusy(false)
    }
  }

  const toggleFocusSkill = (skillName) => {
    const next = focusSkills.includes(skillName)
      ? focusSkills.filter((s) => s !== skillName)
      : [...focusSkills, skillName]
    applyCareerFilter(goalId, next)
  }

  const toggleReg = async (id) => {
    const res = await api(`/api/student/career/drives/${id}/register`, { method: 'POST' })
    toast(res.registered ? 'Drive registered! Deadlines added to priority score.' : 'Drive unregistered')
    load()
  }

  const analyzeJD = async (e) => {
    e.preventDefault()
    if (!jdText.trim()) return
    const res = await api('/api/student/career/paste-jd', {
      method: 'POST',
      body: { title: jdTitle || 'Custom JD', jd_text: jdText },
    })
    setJdResult(res)
  }

  const refreshCourses = async () => {
    setCourseBusy(true)
    try {
      const co = await api(`/api/student/career/courses${buildCareerQuery(goalId, focusSkills, true)}`)
      setCoursesData(co)
      toast('AI updated your top 10 free & upcoming courses!')
    } catch (ex) {
      toast(ex.message)
    } finally {
      setCourseBusy(false)
    }
  }

  const refreshProjects = async () => {
    setProjBusy(true)
    try {
      const pr = await api(`/api/student/career/projects${buildCareerQuery(goalId, focusSkills, true)}`)
      setProjects(pr)
      toast('AI generated fresh project recommendations!')
    } catch (ex) {
      toast(ex.message)
    } finally {
      setProjBusy(false)
    }
  }

  const addCoursePlan = async (course) => {
    if (typeof course.id === 'number') {
      const res = await api('/api/student/career/courses/study-plan', {
        method: 'POST',
        body: { course_id: course.id, weeks: 3 },
      })
      toast(`Added ${res.created_tasks} weekly course tasks to your roadmap!`)
    } else {
      const res = await api('/api/student/career/courses/study-plan-custom', {
        method: 'POST',
        body: { title: course.title, duration_hours: course.duration_hours || 10, weeks: 3 },
      })
      toast(`Added ${res.created_tasks} weekly course tasks to your roadmap!`)
    }
  }

  const addProjectPlan = async (project) => {
    if (project.db_project_id) {
      const res = await api(`/api/student/career/projects/${project.db_project_id}/add-milestones`, { method: 'POST' })
      toast(`Added ${res.created_milestones} project milestones to your roadmap!`)
    } else {
      const res = await api('/api/student/career/projects/add-custom-milestones', {
        method: 'POST',
        body: {
          title: project.title,
          milestones: project.milestones || [],
          estimated_hours: project.estimated_hours || 20,
        },
      })
      toast(`Added ${res.created_milestones} project milestones to your roadmap!`)
    }
  }

  const submitMock = async () => {
    const skills = mockDrive.gap?.missing_skills?.map((m) => m.name) || ['SQL']
    const res = await api('/api/student/career/mock-interview', {
      method: 'POST',
      body: {
        prompt: `Explain how you would solve a ${mockDrive.role} problem at ${mockDrive.company_name} using ${skills.join(', ')}.`,
        skills,
        answer: mockAns,
      },
    })
    setMockFeedback(res)
  }

  const submitProjCheck = async () => {
    let res
    if (projCheck.db_project_id) {
      res = await api('/api/student/career/projects/verify-check', {
        method: 'POST',
        body: { project_id: projCheck.db_project_id, answers: projAnswers },
      })
    } else {
      res = await api('/api/student/career/projects/verify-custom', {
        method: 'POST',
        body: {
          title: projCheck.title,
          description: projCheck.description || '',
          skills_covered: projCheck.skills_covered || [],
          answers: projAnswers,
        },
      })
    }
    setProjResult(res)
    if (res.skills_upgraded) toast('Skill levels upgraded after project verification!')
  }

  const availGoals = coursesData?.available_goals || []
  const goalSkills = coursesData?.goal_skills || []
  const upcomingCourses = coursesData?.upcoming_courses || []
  const selfPacedCourses = (coursesData?.top_courses || []).filter(
    (c) => !c.is_upcoming && !c.start_date
  )

  const renderGoalSkillFilter = () => (
    <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2.5">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-xs font-bold uppercase tracking-wide mut">
          Career Goal &amp; Skills Filter (Updates AI Courses &amp; Projects)
        </span>
        {(goalId || focusSkills.length > 0) && (
          <button type="button" className="btn s g" onClick={() => applyCareerFilter(null, [])}>
            Reset Filter
          </button>
        )}
      </div>

      {availGoals.length > 0 ? (
        <div className="flex flex-wrap gap-1.5 items-center">
          <span className="text-xs font-semibold mut mr-1">Goal:</span>
          <button
            type="button"
            className={`branch-pill ${!goalId ? 'on' : ''}`}
            onClick={() => applyCareerFilter(null, [])}
          >
            All Selected Goals
          </button>
          {availGoals.map((g) => (
            <button
              key={g.id}
              type="button"
              className={`branch-pill ${goalId === g.id ? 'on' : ''}`}
              onClick={() => applyCareerFilter(g.id, [])}
            >
              {g.name}
            </button>
          ))}
        </div>
      ) : (
        <div className="text-xs mut">Select your career goals in Skills &amp; gap to tailor recommendations.</div>
      )}

      {goalSkills.length > 0 && (
        <div className="flex flex-wrap gap-1.5 items-center">
          <span className="text-xs font-semibold mut mr-1">Skills for goal (tap to focus):</span>
          {goalSkills.map((sk) => {
            const active = focusSkills.includes(sk.name)
            return (
              <button
                key={sk.id}
                type="button"
                className={`branch-pill ${active ? 'on' : ''}`}
                onClick={() => toggleFocusSkill(sk.name)}
              >
                {active ? '✓ ' : ''}
                {sk.name} {sk.wants_to_learn ? '(To learn)' : `(${sk.current_tier})`}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )

  return (
    <div className="grid gap-6">
      <div className="tabs">
        {['On-campus drives', 'Off-campus openings', 'Paste a JD', 'AI Free Courses', 'AI Project Ideas'].map((lbl, i) => (
          <button key={lbl} type="button" className={tab === i ? 'on' : ''} onClick={() => setTab(i)}>
            {lbl}
          </button>
        ))}
      </div>

      {tab === 0 && drivesData && (
        <div className="grid gap-6">
          <div className="grid g3">
            <Stat t="Drives at college" v={drivesData.campus_fit.total_drives} d="" />
            <Stat t="Match your goal" v={drivesData.campus_fit.goal_matches} d="" />
            <Stat t="Eligible for you" v={drivesData.campus_fit.eligible_count} d="" />
          </div>
          <AIBox text={drivesData.campus_fit.summary} label={drivesData.campus_fit.label} />
          <div className="grid g2">
            {drivesData.drives.map((d) => {
              const pct = d.gap.total_count ? (d.gap.matched_count / d.gap.total_count) * 100 : 0
              return (
                <div key={d.id} className="card lift">
                  <div className="flex justify-between items-start gap-2">
                    <div>
                      <h3 className="mb-0">{d.company_name}</h3>
                      <small className="mut">
                        {d.role} · {d.package_display} · {d.days_left != null ? `${d.days_left} days left` : 'Date not listed'}
                      </small>
                    </div>
                    <span className={`chip ${d.eligible ? 'ok' : 'warn'}`}>{d.eligible ? 'Eligible' : 'Check eligibility'}</span>
                  </div>

                  {d.domain && <small className="mut block">{d.domain}</small>}
                  {d.jd_text && <p className="mut text-sm my-2">{d.jd_text}</p>}
                  {(d.skills_text || []).length > 0 && (
                    <p className="text-sm my-1">
                      <b>Technical skills:</b> {d.skills_text.join(', ')}
                    </p>
                  )}
                  {(d.other_skills_text || []).length > 0 && (
                    <p className="text-sm my-1">
                      <b>Other skills:</b> {d.other_skills_text.join(', ')}
                    </p>
                  )}

                  <p className="text-sm my-2">
                    <b>{d.gap.match_label}</b>
                    {d.gap.learn_first ? ` · Learn first: ${d.gap.learn_first}` : ''}
                  </p>
                  <Bar pct={pct} />
                  {!d.eligible && <small className="mut block mt-1">{d.eligibility_note}</small>}
                  <div className="mt-2">
                    <GapSkills
                      missing={d.gap.missing_skills}
                      unmapped={d.gap.unmapped_terms}
                      onVerify={verifySkill}
                      onCourses={() => showCoursesForGaps(d.gap.missing_skills, d.goal_id)}
                    />
                  </div>

                  <div className="flex flex-wrap gap-2 mt-3">
                    <button type="button" className={`btn s ${d.registered ? 'g' : ''}`} onClick={() => toggleReg(d.id)}>
                      {d.registered ? 'Registered ✓' : 'Register & track deadline'}
                    </button>
                    <button
                      type="button"
                      className="btn s g"
                      onClick={() => {
                        setMockDrive(d)
                        setMockAns('')
                        setMockFeedback(null)
                      }}
                    >
                      Mock interview
                    </button>
                    {d.registration_link && (
                      <a className="btn s g" href={d.registration_link} target="_blank" rel="noreferrer">
                        Portal link
                      </a>
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {tab === 1 && (
        <div className="grid gap-4">
          <div className="card flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h3 className="mb-0">
                Off-campus openings{openings.length ? ` · ${openings.length} companies` : ''}
              </h3>
              <small className="mut">
                Matched to your career goal and the skills you already know, best match first. Package and interview dates
                are shown when announced. Updated every morning.
              </small>
              {openNote && <small className="block mt-1 font-semibold">{openNote}</small>}
            </div>
            <button type="button" className="btn s" disabled={openBusy} onClick={findNewOpenings}>
              {openBusy ? 'Searching...' : 'Find new openings'}
            </button>
          </div>

          {!openings.length && (
            <div className="card text-sm mut">
              No open roles yet for your goal. Tap &quot;Find new openings&quot; (pick a career goal first).
            </div>
          )}

          <div className="grid g2">
            {openings.map((o) => (
              <div key={o.id} className="card grid gap-3 content-start">
                <div className="flex justify-between items-start gap-2">
                  <div>
                    <h3 className="mb-0">{o.title}</h3>
                    <small className="mut">
                      {o.company} · {o.location}
                    </small>
                  </div>
                  <div className="flex gap-1.5 flex-wrap justify-end">
                    {o.is_new && <span className="chip ok">New</span>}
                    {o.gap.total_count > 0 && (
                      <span className={`chip ${o.skill_match_pct >= 60 ? 'ok' : o.skill_match_pct >= 30 ? 'warn' : ''}`}>
                        {o.skill_match_pct}% skill match
                      </span>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <span className="text-xs font-bold uppercase tracking-wide mut block">Package</span>
                    <b>{o.salary_display}</b>
                  </div>
                  <div>
                    <span className="text-xs font-bold uppercase tracking-wide mut block">Interview / drive</span>
                    <b>{o.interview_date ? prettyDay(o.interview_date) : 'Not announced yet'}</b>
                  </div>
                  {o.closing_date && (
                    <div className="col-span-2">
                      <span className="text-xs font-bold uppercase tracking-wide mut block">Apply by</span>
                      <b>{prettyDay(o.closing_date)}</b>
                    </div>
                  )}
                </div>

                {o.required_skills?.length > 0 && (
                  <div className="grid gap-1">
                    <span className="text-xs font-bold uppercase tracking-wide mut">Skills required</span>
                    <div className="flex flex-wrap gap-1.5">
                      {o.required_skills.map((sk) => {
                        const known = o.gap.matched_skills.some((m) => m.name.toLowerCase() === sk.toLowerCase())
                        return (
                          <span key={sk} className={`clean-chip ${known ? 'ok' : ''}`}>
                            {known ? '✓ ' : ''}
                            {sk}
                          </span>
                        )
                      })}
                    </div>
                  </div>
                )}

                {o.description && (
                  <div className="text-sm">
                    <span className={openJd === o.id ? '' : 'line-clamp-3'}>{o.description}</span>
                    <button type="button" className="block text-xs font-bold underline mt-1" onClick={() => setOpenJd(openJd === o.id ? null : o.id)}>
                      {openJd === o.id ? 'Show less' : 'Read full description'}
                    </button>
                  </div>
                )}

                <div className="grid gap-1">
                  <small className="mut">
                    {o.gap.match_label}
                    {o.gap.missing_skills.length > 0 ? ` · Learn next: ${o.gap.learn_first}` : ''}
                  </small>
                  <Bar pct={o.gap.total_count ? (o.gap.matched_count / o.gap.total_count) * 100 : 0} color="var(--ac2)" />
                </div>
                <GapSkills
                  missing={o.gap.missing_skills}
                  unmapped={o.gap.unmapped_terms}
                  onVerify={verifySkill}
                  onCourses={() => showCoursesForGaps(o.gap.missing_skills, o.goal_id || null)}
                />

                {o.url && (
                  <div className="flex items-center gap-2 flex-wrap">
                    <a className="btn s" href={o.url} target="_blank" rel="noreferrer">
                      Open company page
                    </a>
                    <small className="mut">{new URL(o.url).hostname.replace(/^www\./, '')}</small>
                  </div>
                )}
                {o.source === 'ai' && <small className="mut">Link checked automatically. Please confirm final details on the company page.</small>}
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === 2 && (
        <div className="card">
          <h3>Paste any job description</h3>
          <form className="grid gap-3" onSubmit={analyzeJD}>
            <input
              type="text"
              placeholder="Role / company label (optional)"
              value={jdTitle}
              onChange={(e) => setJdTitle(e.target.value)}
            />
            <textarea
              rows={6}
              placeholder="Paste a JD from a company career page or a WhatsApp forward..."
              value={jdText}
              onChange={(e) => setJdText(e.target.value)}
            />
            <div>
              <button className="btn">Analyse skills</button>
            </div>
          </form>
          {jdResult && (
            <div className="mt-4">
              <AIBox
                text={`Matched skills: ${jdResult.matched_skills.join(', ') || 'None'}\n${jdResult.gap.match_label}${jdResult.gap.learn_first ? `\nLearn first: ${jdResult.gap.learn_first}` : ''}`}
                label={jdResult.label}
              />
              <div className="mt-3">
                <GapSkills
                  missing={jdResult.gap.missing_skills}
                  unmapped={jdResult.gap.unmapped_terms}
                  onVerify={verifySkill}
                  onCourses={() => showCoursesForGaps(jdResult.gap.missing_skills)}
                />
              </div>
            </div>
          )}
        </div>
      )}

      {/* TAB 3: AI Free Courses + Upcoming Courses (max 10 referred) */}
      {tab === 3 && coursesData && (
        <div className="grid gap-6">
          <div className="card grid gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h3 className="mb-0">AI Free Course Advisor</h3>
                <small className="mut">
                  Top {coursesData.total_referred ?? coursesData.top_courses.length} free courses (max 10 referred) for your career goal &amp; wanted skills. Auto-updates when new free courses arrive.
                </small>
              </div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="clean-chip ok">Free Only · Max 10</span>
                <button type="button" className="btn s" disabled={courseBusy} onClick={refreshCourses}>
                  {courseBusy ? 'Updating...' : 'Update AI Course Picks'}
                </button>
              </div>
            </div>
            {renderGoalSkillFilter()}
            <AIStatus aiUsed={coursesData.ai_used} reason={coursesData.fallback_reason} what="These course picks" />
            {coursesData.ai_summary && (
              <AIBox
                text={coursesData.ai_summary}
                label={coursesData.ai_used ? (coursesData.web_checked ? 'AI advice · courses checked on the web this week' : 'AI Personalized Advice') : 'Skill-Gap Course Plan'}
              />
            )}
          </div>

          {upcomingCourses.length > 0 && (
            <div className="grid gap-3">
              <div className="flex items-center gap-2">
                <h3 className="mb-0">Upcoming Free Courses &amp; Cohorts ({upcomingCourses.length})</h3>
                <span className="chip warn">Upcoming</span>
              </div>
              <div className="grid g2">
                {upcomingCourses.map((c) => (
                  <div key={c.id} className="card lift">
                    <div className="flex justify-between items-start gap-2">
                      <div>
                        <h3 className="mb-0">{c.title}</h3>
                        <small className="mut">
                          {c.platform} · {c.duration_hours} hrs · {c.skill_name}
                        </small>
                      </div>
                      <div className="flex flex-col items-end gap-1">
                        <span className="chip ok">Free</span>
                        <span className="clean-chip warn">
                          {c.days_until_start != null && c.days_until_start >= 0
                            ? `Starts in ${c.days_until_start}d (${c.start_date})`
                            : `Starts ${c.start_date}`}
                        </span>
                      </div>
                    </div>
                    <AIBox text={c.why} label={c.ai_suggested ? 'AI-suggested upcoming course' : c.label} />
                    <div className="flex gap-2 mt-3 flex-wrap">
                      <button type="button" className="btn s" onClick={() => addCoursePlan(c)}>
                        Add to weekly plan
                      </button>
                      <a className="btn s g" href={c.url} target="_blank" rel="noreferrer">
                        Open course
                      </a>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          <div className="grid gap-3">
            <h3 className="mb-0">Available Now · Self-Paced Free Courses ({selfPacedCourses.length})</h3>
            <div className="grid g2">
              {selfPacedCourses.map((c) => (
                <div key={c.id} className="card lift">
                  <div className="flex justify-between items-start gap-2">
                    <div>
                      <h3 className="mb-0">{c.title}</h3>
                      <small className="mut">
                        {c.platform} · {c.duration_hours} hrs · {c.skill_name}
                      </small>
                    </div>
                    <div className="flex gap-1">
                      {c.matches_gap && <span className="clean-chip warn">Closes Gap</span>}
                      <span className="chip ok">Free</span>
                    </div>
                  </div>
                  <AIBox text={c.why} label={c.ai_suggested ? 'AI-suggested free course' : c.label} />
                  <div className="flex gap-2 mt-3 flex-wrap">
                    <button type="button" className="btn s" onClick={() => addCoursePlan(c)}>
                      Add to weekly plan
                    </button>
                    <a className="btn s g" href={c.url} target="_blank" rel="noreferrer">
                      Open course
                    </a>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* TAB 4: AI Project Recommendations */}
      {tab === 4 && (
        <div className="grid gap-5">
          <div className="card grid gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <div>
                <h3 className="mb-0">AI Project Recommendations</h3>
                <small className="mut">
                  Tailored to your chosen career goal and the exact skills you want to build for it.
                </small>
              </div>
              <button type="button" className="btn s" disabled={projBusy} onClick={refreshProjects}>
                {projBusy ? 'Generating Projects...' : 'Update AI Projects'}
              </button>
            </div>
            {renderGoalSkillFilter()}
            {projects.some((p) => String(p.label || '').startsWith('Template idea')) && (
              <AIStatus
                aiUsed={false}
                reason="The AI could not generate ideas right now, so the first card is a generic template. Press Update AI Projects to try again."
                what="The first project card"
              />
            )}
          </div>

          <div className="grid g2">
            {projects.map((p) => (
              <div key={p.id} className="card lift">
                <div className="flex justify-between items-start gap-2">
                  <div>
                    <h3 className="mb-0">{p.title}</h3>
                    <small className="mut">
                      {p.difficulty} · ~{p.estimated_hours} hrs · {(p.skills_covered || []).join(', ')}
                    </small>
                  </div>
                  <span className={`chip ${p.ai_generated ? 'warn' : 'car'}`}>
                    {p.ai_generated ? 'AI Recommended' : p.label}
                  </span>
                </div>
                {p.description && <p className="text-sm my-2">{p.description}</p>}
                <AIBox text={`${p.tech_stack?.length ? `Tech stack: ${p.tech_stack.join(', ')}\n` : ''}${p.why_it_fits}\nInterview tip: ${p.interview_tip}`} label={p.label} />
                {p.semester_guideline && <small className="mut block mt-2">Semester note: {p.semester_guideline}</small>}
                <ul className="list-disc pl-5 text-xs my-2">
                  {(p.milestones || []).map((m, i) => (
                    <li key={i}>{m}</li>
                  ))}
                </ul>
                <div className="flex gap-2 mt-2 flex-wrap">
                  <button type="button" className="btn s" onClick={() => addProjectPlan(p)}>
                    Turn into milestones
                  </button>
                  <button
                    type="button"
                    className="btn s g"
                    onClick={() => {
                      setProjCheck(p)
                      setProjAnswers(['', '', ''])
                      setProjResult(null)
                    }}
                  >
                    Verify &amp; upgrade skills
                  </button>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}

      <Modal open={!!mockDrive} onClose={() => setMockDrive(null)} title={mockDrive ? `Mock Interview · ${mockDrive.company_name}` : ''}>
        {mockDrive && (
          <div className="grid gap-3">
            <p className="text-sm font-semibold">
              Practice prompt: Explain how you would approach a {mockDrive.role} case using your target skills.
            </p>
            <textarea rows={4} value={mockAns} onChange={(e) => setMockAns(e.target.value)} placeholder="Type your structured answer..." />
            <button type="button" className="btn s" onClick={submitMock}>
              Get AI feedback
            </button>
            {mockFeedback && (
              <AIBox text={`Score: ${mockFeedback.score}/${mockFeedback.max_marks}\n${mockFeedback.feedback}`} label={mockFeedback.label} />
            )}
          </div>
        )}
      </Modal>

      <Modal open={!!projCheck} onClose={() => setProjCheck(null)} title={projCheck ? `Verify Project: ${projCheck.title}` : ''}>
        {projCheck && (
          <div className="grid gap-3">
            <p className="text-xs mut">Answer 3 short questions about your implementation to upgrade your verified skill level:</p>
            {[
              '1. What architecture or schema did you build?',
              '2. What was the hardest technical problem and how did you solve it?',
              '3. What metrics or results did you achieve?',
            ].map((q, idx) => (
              <label key={idx} className="grid gap-1 text-sm font-semibold">
                {q}
                <textarea
                  rows={2}
                  value={projAnswers[idx]}
                  onChange={(e) => {
                    const copy = [...projAnswers]
                    copy[idx] = e.target.value
                    setProjAnswers(copy)
                  }}
                />
              </label>
            ))}
            <button type="button" className="btn s" onClick={submitProjCheck}>
              Submit 3-question check
            </button>
            {projResult && (
              <AIBox text={`Score: ${projResult.score}/${projResult.max_marks} — ${projResult.feedback}`} label={projResult.label} />
            )}
          </div>
        )}
      </Modal>
    </div>
  )
}
