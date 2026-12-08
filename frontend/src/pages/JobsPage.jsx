import { useEffect, useState } from 'react'
import { useLocation, useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { useVerifySkill } from '../useVerifySkill'
import { AIBox, Bar, Empty, GapSkills, Modal, Stat } from '../ui'
import { FreeOpportunities } from '../components/FreeOpportunities'

// One component, four sidebar pages: mode "courses", "projects" (each ONE AI-updated list for the career goal & skills
// picked on the page) and "jobs" (tabs: 0 on-campus drives, 1 off-campus openings, 2 paste a JD).
const MODE_TAB = { courses: 3, projects: 4, jobs: 0 }

export function JobsPage({ mode = 'jobs' }) {
  const { user, toast } = useApp()
  const verifySkill = useVerifySkill()
  const location = useLocation()
  const navigate = useNavigate()
  const [tab, setTab] = useState(0)
  const [drivesData, setDrivesData] = useState(null)
  const [coursesData, setCoursesData] = useState(null)
  const [goalId, setGoalId] = useState(null)
  const [openBusy, setOpenBusy] = useState(false)
  const [focusSkills, setFocusSkills] = useState([])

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
    if (mode !== 'jobs') {
      // courses / projects / internships pages only need the fast SQL goal & skills filter chips
      setCoursesData(await api(`/api/student/career/scope${q}`))
      return
    }
    const [dr, co] = await Promise.all([
      api('/api/student/career/drives'),
      api(`/api/student/career/scope${q}`),
    ])
    setDrivesData(dr)
    setCoursesData(co)
  }

  // Load everything, then apply a career filter that another page asked for
  // (/jobs?tab=3&focus=SQL,Python&goal=2 from "Courses & projects for these gaps").
  useEffect(() => {
    if (!user) return
    ;(async () => {
      await load()
      const p = new URLSearchParams(location.search)
      const focus = (p.get('focus') || '').split(',').filter(Boolean)
      if (mode === 'jobs' && p.get('tab')) setTab(Number(p.get('tab')))
      if (focus.length || p.get('goal')) await applyCareerFilter(p.get('goal') ? Number(p.get('goal')) : null, focus)
    })()
  }, [user, location.key])

  // Courses and projects for exactly the skills a role is missing
  const gapNames = (missing) => [...new Set(missing.flatMap((m) => (m.any_of && m.alternatives?.length > 1 ? m.alternatives.map((a) => a.name) : [m.name])))]
  const showCoursesForGaps = async (missing, nextGoalId = null) => {
    const q = new URLSearchParams({ focus: gapNames(missing).join(',') })
    if (nextGoalId) q.set('goal', String(nextGoalId))
    navigate(`/courses?${q.toString()}`)
  }

  const pickedDriveId = Number(new URLSearchParams(location.search).get('drive'))

  if (!user) return <Empty t="Opportunities" d="Sign in to see courses, projects, internships and jobs picked for you." />

  const prettyDay = (iso) =>
    new Date(`${iso}T00:00:00`).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })

  const applyCareerFilter = async (nextGoalId, nextFocusSkills) => {
    setGoalId(nextGoalId)
    setFocusSkills(nextFocusSkills)
    try {
      setCoursesData(await api(`/api/student/career/scope${buildCareerQuery(nextGoalId, nextFocusSkills, false)}`))
    } catch (ex) {
      toast(ex.message)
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

  const renderGoalSkillFilter = (what = 'results') => (
    <div className="p-3 rounded-xl border-2 border-[var(--bd)] bg-[var(--bg)] grid gap-2.5">
      <div className="flex items-center justify-between gap-2 flex-wrap">
        <span className="text-xs font-bold uppercase tracking-wide mut">
          Pick a career goal or skills to narrow your {what}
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
      {mode === 'jobs' && (
        <div className="tabs">
          {[['On-campus drives', 0], ['Off-campus jobs', 1], ['Paste a JD', 2]].map(([lbl, i]) => (
            <button key={lbl} type="button" className={tab === i ? 'on' : ''} onClick={() => setTab(i)}>
              {lbl}
            </button>
          ))}
        </div>
      )}

      {/* Courses, projects and internships are ONE AI-updated list each, picked for the career goal and skills chosen here */}
      {mode !== 'jobs' && (
        <div className="grid gap-4">
          <div className="card">{renderGoalSkillFilter(mode)}</div>
          <FreeOpportunities
            kind={mode === 'courses' ? 'course' : 'project'}
            goalId={goalId}
            focusSkills={focusSkills}
            onVerifyProject={
              mode === 'projects'
                ? (p) => {
                    setProjCheck(p)
                    setProjAnswers(['', '', ''])
                    setProjResult(null)
                  }
                : null
            }
          />
        </div>
      )}

      {mode === 'jobs' && tab === 0 && drivesData && (
        <div className="grid gap-6">
          <div className="card flex items-center justify-between gap-3 flex-wrap">
            <div>
              <h3 className="mb-0">On-campus drives</h3>
              <small className="mut">Companies visiting your college, checked against your skills.</small>
            </div>
            <button type="button" className="btn s" disabled={openBusy} onClick={async () => { setOpenBusy(true); try { await load() } catch (ex) { toast(ex.message) } finally { setOpenBusy(false) } }}>
              {openBusy ? 'Refreshing...' : 'Refresh drives'}
            </button>
          </div>
          <div className="grid g3">
            <Stat t="Drives at college" v={drivesData.campus_fit.total_drives} d="" />
            <Stat t="Match your goal" v={drivesData.campus_fit.goal_matches} d="" />
            <Stat t="Eligible for you" v={drivesData.campus_fit.eligible_count} d="" />
          </div>
          <AIBox text={drivesData.campus_fit.summary} label={drivesData.campus_fit.label} />
          {pickedDriveId > 0 && (
            <div>
              <button type="button" className="btn s g" onClick={() => navigate('/jobs?tab=0')}>
                ← Show all drives
              </button>
            </div>
          )}
          <div className="grid g2">
            {drivesData.drives.filter((d) => !pickedDriveId || d.id === pickedDriveId).map((d) => {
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

      {/* Off-campus jobs: ONE verified list picked for the student's own career goal(s) and skills */}
      {mode === 'jobs' && tab === 1 && (
        <div className="grid gap-4">
          <div className="card">{renderGoalSkillFilter('off-campus jobs')}</div>
          <FreeOpportunities kind="job" goalId={goalId} focusSkills={focusSkills} />
        </div>
      )}

      {mode === 'jobs' && tab === 2 && (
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
