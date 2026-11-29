import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { AIBox, Bar, Empty, Modal, Stat } from '../ui'

export function JobsPage() {
  const { user, toast } = useApp()
  const [tab, setTab] = useState(0)
  const [drivesData, setDrivesData] = useState(null)
  const [openings, setOpenings] = useState([])
  const [coursesData, setCoursesData] = useState(null)
  const [projects, setProjects] = useState([])
  const [jdTitle, setJdTitle] = useState('')
  const [jdText, setJdText] = useState('')
  const [jdResult, setJdResult] = useState(null)
  const [mockDrive, setMockDrive] = useState(null)
  const [mockAns, setMockAns] = useState('')
  const [mockFeedback, setMockFeedback] = useState(null)
  const [projCheck, setProjCheck] = useState(null)
  const [projAnswers, setProjAnswers] = useState(['', '', ''])
  const [projResult, setProjResult] = useState(null)

  const load = async () => {
    if (!user) return
    const [dr, op, co, pr] = await Promise.all([
      api('/api/student/career/drives'),
      api('/api/student/career/openings'),
      api('/api/student/career/courses'),
      api('/api/student/career/projects'),
    ])
    setDrivesData(dr)
    setOpenings(op)
    setCoursesData(co)
    setProjects(pr)
  }

  useEffect(() => {
    load()
  }, [user])

  if (!user) return <Empty t="Opportunities" d="Sign in to view on-campus drives, off-campus openings, paste a JD, and get top 10 free courses & projects." />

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

  const addCoursePlan = async (courseId) => {
    const res = await api('/api/student/career/courses/study-plan', {
      method: 'POST',
      body: { course_id: courseId, weeks: 3 },
    })
    toast(`Added ${res.created_tasks} weekly course tasks to your roadmap!`)
  }

  const addProjectPlan = async (projectId) => {
    const res = await api(`/api/student/career/projects/${projectId}/add-milestones`, { method: 'POST' })
    toast(`Added ${res.created_milestones} project milestones to your roadmap!`)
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
    const res = await api('/api/student/career/projects/verify-check', {
      method: 'POST',
      body: { project_id: projCheck.id, answers: projAnswers },
    })
    setProjResult(res)
    if (res.skills_upgraded) toast('Skill levels upgraded after project verification!')
  }

  return (
    <div className="grid gap-6">
      <div className="tabs">
        {['On-campus drives', 'Off-campus openings', 'Paste a JD', 'Top 10 free courses', 'Project ideas'].map((lbl, i) => (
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

                  <p className="text-sm my-2">
                    <b>{d.gap.match_label}</b>
                    {d.gap.learn_first ? ` · Learn first: ${d.gap.learn_first}` : ''}
                  </p>
                  <Bar pct={pct} />
                  {!d.eligible && <small className="mut block mt-1">{d.eligibility_note}</small>}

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
        <div className="grid g2">
          {openings.map((o) => (
            <div key={o.id} className="card lift">
              <div className="flex justify-between items-start gap-2">
                <div>
                  <h3 className="mb-0">{o.title}</h3>
                  <small className="mut">
                    {o.company} · {o.location} · {o.source}
                  </small>
                </div>
                <span className={`chip ${o.salary_display === 'Not listed' ? '' : 'ok'}`}>
                  Salary: {o.salary_display}
                </span>
              </div>
              <p className="text-sm my-2">{o.gap.match_label}</p>
              <Bar pct={o.gap.total_count ? (o.gap.matched_count / o.gap.total_count) * 100 : 0} color="var(--ac2)" />
              {o.url && (
                <a className="btn s mt-3" href={o.url} target="_blank" rel="noreferrer">
                  Open listing
                </a>
              )}
            </div>
          ))}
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
            </div>
          )}
        </div>
      )}

      {tab === 3 && coursesData && (
        <div className="grid g2">
          {coursesData.top_courses.map((c) => (
            <div key={c.id} className="card lift">
              <div className="flex justify-between items-start gap-2">
                <div>
                  <h3 className="mb-0">{c.title}</h3>
                  <small className="mut">
                    {c.platform} · {c.duration_hours} hrs · {c.skill_name}
                  </small>
                </div>
                <span className="chip ok">Free</span>
              </div>
              <AIBox text={c.why} label={c.label} />
              <div className="flex gap-2 mt-3">
                <button type="button" className="btn s" onClick={() => addCoursePlan(c.id)}>
                  Add to weekly plan
                </button>
                <a className="btn s g" href={c.url} target="_blank" rel="noreferrer">
                  Open course
                </a>
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === 4 && (
        <div className="grid g2">
          {projects.map((p) => (
            <div key={p.id} className="card lift">
              <div className="flex justify-between items-start gap-2">
                <div>
                  <h3 className="mb-0">{p.title}</h3>
                  <small className="mut">
                    {p.difficulty} · ~{p.estimated_hours} hrs · {p.skills_covered.join(', ')}
                  </small>
                </div>
                <span className="chip car">{p.label}</span>
              </div>
              <p className="text-sm my-2">{p.why_it_fits}</p>
              <small className="mut block">Semester note: {p.semester_guideline}</small>
              <ul className="list-disc pl-5 text-xs my-2">
                {p.milestones.map((m, i) => (
                  <li key={i}>{m}</li>
                ))}
              </ul>
              <div className="flex gap-2 mt-2">
                <button type="button" className="btn s" onClick={() => addProjectPlan(p.id)}>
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
                  Verify & upgrade skills
                </button>
              </div>
            </div>
          ))}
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
