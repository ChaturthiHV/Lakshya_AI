import { useEffect, useMemo, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, GapSkills, Modal } from '../ui'

const DAYS = [
  [0, 'Monday'],
  [1, 'Tuesday'],
  [2, 'Wednesday'],
  [3, 'Thursday'],
  [4, 'Friday'],
  [5, 'Saturday'],
  [6, 'Sunday'],
]

const EVENT_TYPES = [
  'internal test',
  'theory exam',
  'practical exam',
  'lab exam',
  'submission',
  'holiday',
  'project review',
  'fest',
  'other',
]

export function OnboardingPage() {
  const { user, meta, refreshMe, toast } = useApp()
  const navigate = useNavigate()
  const p = user?.profile || {}

  const [profForm, setProfForm] = useState({
    scheme_id: p.scheme_id || '',
    branch_id: p.branch_id || '',
    semester: p.semester || 4,
    preferred_language: p.preferred_language || 'English',
    keep_tech_terms_english: p.keep_tech_terms_english ?? true,
    weekly_study_hours: p.weekly_study_hours || 24,
    placement_mode: p.placement_mode || 'both',
    target_package_lpa: p.target_package_lpa ?? '',
  })

  // Multiple Career Goals & Multiple Known Skills
  const [selectedGoals, setSelectedGoals] = useState(() => {
    const ids = p.career_goal_ids?.length ? p.career_goal_ids : p.career_goal_id ? [p.career_goal_id] : []
    return ids.map(Number)
  })
  const [goalQuery, setGoalQuery] = useState('')

  const [skillsData, setSkillsData] = useState(null)
  const [selectedSkills, setSelectedSkills] = useState([])
  const [skillQuery, setSkillQuery] = useState('')
  const [skillCategory, setSkillCategory] = useState('ALL')

  // Quiz modal for known skills -> Beginner / Intermediate / Advanced
  const [quiz, setQuiz] = useState(null)
  const [quizAns, setQuizAns] = useState({})
  const [quizResult, setQuizResult] = useState(null)
  const [quizBusy, setQuizBusy] = useState(false)

  // Add new skill / career goal (pending admin approval)
  const [addSkillOpen, setAddSkillOpen] = useState(false)
  const [newSkill, setNewSkill] = useState({ name: '', category: 'Technical' })
  const [addGoalOpen, setAddGoalOpen] = useState(false)
  const [newGoal, setNewGoal] = useState({ name: '', description: '', skill_ids: [] })

  // Class Timetable (without lab_batch)
  const [slots, setSlots] = useState([])
  const [slotForm, setSlotForm] = useState({
    day_of_week: 0,
    start_time: '09:00',
    end_time: '10:00',
    label: '',
  })

  // Academic Calendar
  const [events, setEvents] = useState([])
  const [evForm, setEvForm] = useState({
    title: '',
    event_type: 'internal test',
    start_date: '',
    end_date: '',
    subject_code: '',
  })
  const [calReview, setCalReview] = useState(null)
  const [uploadingCal, setUploadingCal] = useState(false)

  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState('')

  const loadSkills = async () => {
    const sk = await api('/api/student/career/skills')
    setSkillsData(sk)
    setSelectedSkills((sk.skills || []).filter((s) => s.is_known).map((s) => s.id))
  }

  const loadSaved = async () => {
    try {
      const [sl, cal] = await Promise.all([
        api('/api/student/planning/timetable/slots'),
        api('/api/student/planning/calendar'),
        loadSkills(),
      ])
      setSlots(sl || [])
      setEvents((cal?.events || []).filter((e) => e.scope === 'student' || e.scope === 'college'))
    } catch {
      // ignore initial fetch error
    }
  }

  useEffect(() => {
    if (user) loadSaved()
  }, [user])

  const filteredGoals = useMemo(() => {
    const q = goalQuery.trim().toLowerCase()
    const list = meta.goals || []
    if (!q) return list
    return list.filter((g) => g.name.toLowerCase().includes(q) || (g.description || '').toLowerCase().includes(q))
  }, [meta.goals, goalQuery])

  const skillCategories = useMemo(() => {
    const cats = new Set((skillsData?.skills || []).map((s) => s.category || 'Technical'))
    return ['ALL', ...Array.from(cats).sort()]
  }, [skillsData])

  const filteredSkills = useMemo(() => {
    const q = skillQuery.trim().toLowerCase()
    const list = (skillsData?.skills || []).filter(
      (s) => skillCategory === 'ALL' || (s.category || 'Technical') === skillCategory
    )
    if (!q) return list
    return list.filter((s) => s.name.toLowerCase().includes(q) || (s.category || '').toLowerCase().includes(q))
  }, [skillsData, skillQuery, skillCategory])

  const knownSkillObjects = useMemo(() => {
    const setIds = new Set(selectedSkills)
    return (skillsData?.skills || []).filter((s) => setIds.has(s.id))
  }, [skillsData, selectedSkills])

  const toggleGoal = async (goalId) => {
    const next = selectedGoals.includes(goalId)
      ? selectedGoals.filter((id) => id !== goalId)
      : [...selectedGoals, goalId]
    setSelectedGoals(next)
    await api('/api/auth/profile', {
      method: 'PUT',
      body: { career_goal_ids: next },
    })
    await loadSkills()
  }

  const toggleSkill = async (skillId) => {
    const next = selectedSkills.includes(skillId)
      ? selectedSkills.filter((id) => id !== skillId)
      : [...selectedSkills, skillId]
    setSelectedSkills(next)
    await api('/api/student/career/skills/known', {
      method: 'PUT',
      body: { skill_ids: next },
    })
    await loadSkills()
  }

  // Skills still in a selected goal's gap get the hard-heavy verification quiz; the rest get the balanced ranking quiz.
  const gapSkillIds = new Set(
    (skillsData?.goal_gaps || []).flatMap((g) => (g.skills_to_learn || []).map((x) => x.skill_id))
  )

  const startQuiz = async (skillId, refresh = false, mode) => {
    setQuizBusy(true)
    setQuizResult(null)
    setQuizAns({})
    const skillRow = (skillsData?.skills || []).find((x) => x.id === skillId)
    const useMode = mode || (gapSkillIds.has(skillId) && !skillRow?.is_verified ? 'verify' : 'level')
    try {
      const q = await api(`/api/student/career/diagnostic/${skillId}?refresh=${refresh}&mode=${useMode}`)
      setQuiz(q)
    } catch (ex) {
      toast(ex.message)
    } finally {
      setQuizBusy(false)
    }
  }

  const submitQuiz = async () => {
    const res = await api('/api/student/career/diagnostic/submit', {
      method: 'POST',
      body: { skill_id: quiz.skill_id, attempt_id: quiz.attempt_id, answers: quizAns },
    })
    setQuizResult(res)
    toast(`${quiz.skill_name}: allocated ${res.verified_tier}!`)
    await loadSkills()
  }

  const submitSuggestSkill = async (e) => {
    e.preventDefault()
    if (!newSkill.name.trim()) return
    try {
      const res = await api('/api/student/career/skills/suggest', { method: 'POST', body: newSkill })
      toast(res.message)
      setNewSkill({ name: '', category: 'Technical' })
      setAddSkillOpen(false)
      await loadSkills()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const submitSuggestGoal = async (e) => {
    e.preventDefault()
    if (!newGoal.name.trim()) return
    try {
      const res = await api('/api/student/career/goals/suggest', { method: 'POST', body: newGoal })
      toast(res.message)
      setNewGoal({ name: '', description: '', skill_ids: [] })
      setAddGoalOpen(false)
      await loadSkills()
    } catch (ex) {
      toast(ex.message)
    }
  }

  const addSlot = async (e) => {
    e?.preventDefault()
    if (!slotForm.label.trim()) return setErr('Enter a subject or class label for the timetable slot')
    setErr('')
    await api('/api/student/planning/timetable/slots', {
      method: 'POST',
      body: {
        day_of_week: Number(slotForm.day_of_week),
        start_time: slotForm.start_time,
        end_time: slotForm.end_time,
        label: slotForm.label.trim(),
      },
    })
    setSlotForm((f) => ({ ...f, label: '' }))
    toast('Class slot saved')
    await loadSaved()
  }

  const removeSlot = async (id) => {
    await api(`/api/student/planning/timetable/slots/${id}`, { method: 'DELETE' })
    toast('Class slot removed')
    await loadSaved()
  }

  const uploadTimetableCsv = async (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    const fd = new FormData()
    fd.append('file', f)
    try {
      const res = await api('/api/student/planning/timetable/upload-csv', { method: 'POST', body: fd })
      toast(`Imported ${res.imported} class slot(s)`)
      await loadSaved()
    } catch (ex) {
      setErr(ex.message)
    }
  }

  const addEvent = async (e) => {
    e?.preventDefault()
    if (!evForm.title.trim() || !evForm.start_date) return setErr('Enter event title and start date')
    setErr('')
    await api('/api/student/planning/calendar/events', {
      method: 'POST',
      body: {
        title: evForm.title.trim(),
        event_type: evForm.event_type,
        start_date: evForm.start_date,
        end_date: evForm.end_date || evForm.start_date,
        subject_code: evForm.subject_code.trim() || null,
      },
    })
    setEvForm({ title: '', event_type: 'internal test', start_date: '', end_date: '', subject_code: '' })
    toast('Calendar event saved')
    await loadSaved()
  }

  const removeEvent = async (id) => {
    await api(`/api/student/planning/calendar/events/${id}`, { method: 'DELETE' })
    toast('Calendar event removed')
    await loadSaved()
  }

  const uploadCalendarFile = async (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    setUploadingCal(true)
    setErr('')
    try {
      const fd = new FormData()
      fd.append('file', f)
      const res = await api('/api/student/planning/calendar/upload-preview', { method: 'POST', body: fd })
      setCalReview(res.rows || [])
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setUploadingCal(false)
    }
  }

  const confirmCalendarReview = async () => {
    const valid = (calReview || []).filter((r) => r.valid)
    if (!valid.length) return setCalReview(null)
    const res = await api('/api/student/planning/calendar/confirm', {
      method: 'POST',
      body: {
        events: valid.map((r) => ({
          title: r.title,
          event_type: r.event_type,
          start_date: r.start_date,
          end_date: r.end_date || r.start_date,
          subject_code: r.subject_code || null,
          confidence: r.confidence ?? 1.0,
        })),
      },
    })
    setCalReview(null)
    toast(`Saved ${res.saved} calendar event(s)`)
    await loadSaved()
  }

  const saveAndContinue = async (e) => {
    e.preventDefault()
    setBusy(true)
    setErr('')
    try {
      if (slotForm.label.trim()) {
        await api('/api/student/planning/timetable/slots', {
          method: 'POST',
          body: {
            day_of_week: Number(slotForm.day_of_week),
            start_time: slotForm.start_time,
            end_time: slotForm.end_time,
            label: slotForm.label.trim(),
          },
        })
      }
      if (evForm.title.trim() && evForm.start_date) {
        await api('/api/student/planning/calendar/events', {
          method: 'POST',
          body: {
            title: evForm.title.trim(),
            event_type: evForm.event_type,
            start_date: evForm.start_date,
            end_date: evForm.end_date || evForm.start_date,
            subject_code: evForm.subject_code.trim() || null,
          },
        })
      }

      await api('/api/student/career/skills/known', {
        method: 'PUT',
        body: { skill_ids: selectedSkills },
      })

      await api('/api/auth/profile', {
        method: 'PUT',
        body: {
          scheme_id: profForm.scheme_id ? Number(profForm.scheme_id) : null,
          branch_id: profForm.branch_id ? Number(profForm.branch_id) : null,
          semester: Number(profForm.semester),
          preferred_language: profForm.preferred_language,
          keep_tech_terms_english: profForm.keep_tech_terms_english,
          weekly_study_hours: Number(profForm.weekly_study_hours),
          placement_mode: profForm.placement_mode,
          career_goal_ids: selectedGoals,
          target_package_lpa: profForm.target_package_lpa === '' ? null : Number(profForm.target_package_lpa),
          profile_completed: true,
        },
      })
      await refreshMe()
      toast('Profile, skills, goals, timetable & calendar saved!')
      navigate('/', { replace: true })
    } catch (ex) {
      setErr(ex.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
    <form className="grid gap-6" onSubmit={saveAndContinue}>
      <div className="card hero">
        <div className="grid place-content-center text-center px-3 py-2 border-2 border-amber-300/60 rounded-xl bg-white/5">
          <div className="big text-amber-300">Setup</div>
          <small className="text-indigo-200 text-xs mt-1">{user?.usn || 'Student'}</small>
        </div>
        <div>
          <h2 className="text-3xl mb-1">Complete your profile, {user?.name?.split(' ')[0]}</h2>
          <p className="mut text-sm mb-3">
            Select the skills you know (take a quick quiz for Beginner / Intermediate / Advanced), pick multiple career goals to see missing skills, and save your class timetable &amp; academic calendar.
          </p>
          <div className="flex flex-wrap gap-2">
            <span className="chip ok" style={{ transform: 'none' }}>{selectedSkills.length} Known Skills</span>
            <span className="chip car" style={{ transform: 'none' }}>{selectedGoals.length} Career Goals</span>
            <span className="chip" style={{ transform: 'none' }}>{slots.length} Class Slots</span>
            <span className="chip warn" style={{ transform: 'none' }}>{events.length} Calendar Events</span>
          </div>
        </div>
      </div>

      {err && <div className="alert text-sm font-semibold mb-0">{err}</div>}

      {/* 1. Academic Profile */}
      <div className="card lift">
        <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
          <h3 className="mb-0">1. Academic Profile</h3>
          <span className="chip ok">Step 1</span>
        </div>
        <div className="grid sm:grid-cols-3 gap-3">
          <label className="grid gap-1 text-sm font-semibold">
            Scheme
            <select value={profForm.scheme_id} onChange={(e) => setProfForm({ ...profForm, scheme_id: e.target.value })}>
              <option value="">Select scheme</option>
              {meta.schemes.map((s) => (
                <option key={s.id} value={s.id}>{s.name} ({s.kind})</option>
              ))}
            </select>
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Branch
            <select value={profForm.branch_id} onChange={(e) => setProfForm({ ...profForm, branch_id: e.target.value })}>
              <option value="">Select branch</option>
              {meta.branches.map((b) => (
                <option key={b.id} value={b.id}>{b.code} — {b.name}</option>
              ))}
            </select>
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Semester (1-8)
            <input type="number" min={1} max={8} value={profForm.semester} onChange={(e) => setProfForm({ ...profForm, semester: e.target.value })} />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Preferred language
            <select value={profForm.preferred_language} onChange={(e) => setProfForm({ ...profForm, preferred_language: e.target.value })}>
              {(meta.languages || ['English', 'Kannada', 'Hindi']).map((l) => (
                <option key={l}>{l}</option>
              ))}
            </select>
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Weekly study hours
            <input type="number" min={1} max={80} value={profForm.weekly_study_hours} onChange={(e) => setProfForm({ ...profForm, weekly_study_hours: e.target.value })} />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Placement mode
            <select value={profForm.placement_mode} onChange={(e) => setProfForm({ ...profForm, placement_mode: e.target.value })}>
              <option value="both">Both on-campus &amp; off-campus</option>
              <option value="on-campus">On-campus only</option>
              <option value="off-campus">Off-campus only</option>
            </select>
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Target package (LPA)
            <input type="number" step="0.5" min={0} value={profForm.target_package_lpa} onChange={(e) => setProfForm({ ...profForm, target_package_lpa: e.target.value })} />
          </label>
        </div>
      </div>

      {/* 2. Multiple Known Skills + Diagnostic Quiz */}
      <div className="card">
        <div className="flex items-center justify-between gap-2 mb-2 flex-wrap">
          <div>
            <h3 className="mb-0">2. Skills You Know ({selectedSkills.length})</h3>
            <small className="mut">
              Select all skills you already know, then take the AI test on each to allocate <b>Beginner</b>, <b>Intermediate</b>, or <b>Advanced</b>.
            </small>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="clean-chip">Beginner · Intermediate · Advanced</span>
            <button type="button" className="btn s" onClick={() => setAddSkillOpen(true)}>
              + Add Skill
            </button>
          </div>
        </div>

        <div className="grid sm:grid-cols-[1fr_220px] gap-3 my-3">
          <input
            type="text"
            placeholder="Search skills (e.g. Python, SQL, React, Java, Machine Learning...)"
            value={skillQuery}
            onChange={(e) => setSkillQuery(e.target.value)}
          />
          <select value={skillCategory} onChange={(e) => setSkillCategory(e.target.value)}>
            {skillCategories.map((c) => (
              <option key={c} value={c}>
                {c === 'ALL' ? 'All categories' : c}
              </option>
            ))}
          </select>
        </div>

        <small className="mut block mb-1">
          Showing {filteredSkills.length} of {(skillsData?.skills || []).length} skills
        </small>
        <div className="pill-box mb-4" style={{ maxHeight: 340, overflowY: 'auto' }}>
          {filteredSkills.map((s) => {
            const active = selectedSkills.includes(s.id)
            return (
              <button
                key={s.id}
                type="button"
                className={`branch-pill ${active ? 'on' : ''}`}
                onClick={() => toggleSkill(s.id)}
              >
                {active ? '✓ ' : '+ '}
                {s.name}
              </button>
            )
          })}
          {!filteredSkills.length && <span className="mut text-xs">No skills match your search.</span>}
        </div>

        {(skillsData?.pending_requests?.skills || []).length > 0 && (
          <div className="ai text-xs mb-4 mt-0">
            <b>Pending admin approval (skills):</b>{' '}
            {skillsData.pending_requests.skills.map((s) => s.name).join(', ')}
          </div>
        )}

        {knownSkillObjects.length > 0 && (
          <div className="grid md:grid-cols-2 gap-3">
            {knownSkillObjects.map((s) => {
              const tierChip =
                s.verified_tier === 'Advanced' ? 'ok' : s.verified_tier === 'Intermediate' ? 'warn' : ''
              return (
                <div key={s.id} className="clean-row">
                  <div className="flex-1 min-w-[140px] grid gap-1.5">
                    <div className="flex items-center gap-2 flex-wrap">
                      <b>{s.name}</b>
                      <span className={`clean-chip ${tierChip}`}>
                        {s.verified_level ? s.verified_tier : 'Not verified yet'}
                      </span>
                    </div>
                    <Bar pct={(s.effective_level / 5) * 100} color={s.verified_level ? 'var(--ac)' : 'var(--ac2)'} />
                  </div>
                  <div className="flex gap-2 flex-wrap">
                    <button type="button" className="btn s" disabled={quizBusy} onClick={() => startQuiz(s.id)}>
                      {s.verified_level ? 'Retake Quiz' : 'Take Quiz'}
                    </button>
                    <button type="button" className="btn s g" onClick={() => toggleSkill(s.id)}>
                      Remove
                    </button>
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* 3. Multiple Career Goals + Skills I Know vs Skills I Need to Learn */}
      <div className="card">
        <div className="flex items-center justify-between gap-2 mb-2 flex-wrap">
          <div>
            <h3 className="mb-0">3. Career Goals ({selectedGoals.length})</h3>
            <small className="mut">
              Pick one or more career goals to see Skills I know (Beginner / Intermediate / Advanced) and completely new Skills I need to learn.
            </small>
          </div>
          <div className="flex items-center gap-2 flex-wrap">
            <span className="clean-chip car">Multi-select</span>
            <button type="button" className="btn s" onClick={() => setAddGoalOpen(true)}>
              + Add Career Goal
            </button>
          </div>
        </div>

        <input
          type="text"
          className="my-3"
          placeholder="Search career goals (e.g. Data Analyst, Full Stack, AI Engineer...)"
          value={goalQuery}
          onChange={(e) => setGoalQuery(e.target.value)}
        />

        <div className="pill-box mb-4">
          {filteredGoals.map((g) => {
            const active = selectedGoals.includes(g.id)
            return (
              <button
                key={g.id}
                type="button"
                className={`branch-pill ${active ? 'on' : ''}`}
                onClick={() => toggleGoal(g.id)}
              >
                {active ? '✓ ' : '+ '}
                {g.name}
              </button>
            )
          })}
        </div>

        {(skillsData?.pending_requests?.goals || []).length > 0 && (
          <div className="ai text-xs mb-4 mt-0">
            <b>Pending admin approval (career goals):</b>{' '}
            {skillsData.pending_requests.goals.map((g) => g.name).join(', ')}
          </div>
        )}

        {!skillsData?.goal_gaps?.length ? (
          <div className="p-3 rounded-lg border-2 border-dashed border-[var(--ln)] text-sm mut">
            Select at least one career goal above to see Skills I know and Skills I need to learn.
          </div>
        ) : (
          <div className="grid lg:grid-cols-2 gap-4 items-start">
            {skillsData.goal_gaps.map((gg) => {
              const knowList = gg.skills_i_know || gg.known_skills || []
              const learnList = gg.skills_to_learn || gg.missing_skills || []
              return (
                <div key={gg.goal_id} className="p-4 border-2 border-[var(--bd)] rounded-xl bg-[var(--bg)] grid gap-3">
                  <div className="flex items-center justify-between gap-2 flex-wrap">
                    <b>{gg.goal_name}</b>
                    <span className={`clean-chip ${learnList.length === 0 ? 'ok' : 'warn'}`}>
                      {knowList.length} known · {learnList.length} to learn
                    </span>
                  </div>
                  <Bar pct={gg.readiness_pct} color="var(--ok)" />

                  <div className="grid gap-1.5">
                    <div className="text-xs font-bold uppercase tracking-wide mut">
                      Skills I know ({knowList.length})
                    </div>
                    {!knowList.length ? (
                      <div className="text-xs mut">None selected yet.</div>
                    ) : (
                      <div className="flex flex-wrap gap-1.5">
                        {knowList.map((sk) => {
                          const tierTone =
                            sk.current_tier === 'Advanced' ? 'ok' : sk.current_tier === 'Intermediate' ? 'warn' : ''
                          return (
                            <span key={sk.skill_id} className={`clean-chip ${tierTone}`}>
                              {sk.skill_name} · {sk.current_tier}
                            </span>
                          )
                        })}
                      </div>
                    )}
                  </div>

                  <div className="grid gap-1.5 pt-2 border-t border-dashed border-[var(--ln)]">
                    <div className="text-xs font-bold uppercase tracking-wide mut">
                      Skills I need to learn ({learnList.length})
                    </div>
                    {!learnList.length ? (
                      <div className="text-xs font-semibold" style={{ color: 'var(--ok)' }}>
                        All skills covered!
                      </div>
                    ) : (
                      <GapSkills
                        missing={learnList.map((sk) => ({ id: sk.skill_id, name: sk.skill_name, status: sk.status }))}
                        onVerify={async (id) => {
                          try {
                            await api(`/api/student/career/skills/${id}/claim`, { method: 'POST' })
                            await startQuiz(id, false, 'verify')
                          } catch (ex) {
                            toast(ex.message)
                          }
                        }}
                      />
                    )}
                  </div>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {/* 4 & 5: Class Timetable + Academic Calendar */}
      <div className="grid g2 items-start">
        <div className="card">
          <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
            <h3 className="mb-0">4. Class Timetable</h3>
            <label className="btn s g cursor-pointer">
              Upload CSV
              <input type="file" accept=".csv" className="hidden" onChange={uploadTimetableCsv} />
            </label>
          </div>
          <p className="mut text-xs mb-3">
            Add your weekly class slots (or upload CSV with columns: <code>day,start_time,end_time,label</code>).
          </p>

          <div className="grid gap-2 mb-3">
            <div className="grid grid-cols-3 gap-2">
              <label className="grid gap-1 text-xs font-semibold">
                Day
                <select value={slotForm.day_of_week} onChange={(e) => setSlotForm({ ...slotForm, day_of_week: Number(e.target.value) })}>
                  {DAYS.map(([val, lbl]) => (
                    <option key={val} value={val}>{lbl}</option>
                  ))}
                </select>
              </label>
              <label className="grid gap-1 text-xs font-semibold">
                Start
                <input type="time" value={slotForm.start_time} onChange={(e) => setSlotForm({ ...slotForm, start_time: e.target.value })} />
              </label>
              <label className="grid gap-1 text-xs font-semibold">
                End
                <input type="time" value={slotForm.end_time} onChange={(e) => setSlotForm({ ...slotForm, end_time: e.target.value })} />
              </label>
            </div>
            <input
              type="text"
              placeholder="Class / Subject (e.g. DBMS Lecture)"
              value={slotForm.label}
              onChange={(e) => setSlotForm({ ...slotForm, label: e.target.value })}
            />
            <button type="button" className="btn s" onClick={addSlot}>
              + Add Class Slot
            </button>
          </div>

          {!slots.length ? (
            <p className="mut text-xs">No class timetable slots saved yet.</p>
          ) : (
            <div className="grid gap-2 max-h-60 overflow-auto pr-1">
              {slots.map((s) => (
                <div key={s.id} className="clean-row">
                  <div className="flex-1 min-w-[120px] text-sm">
                    <b>{DAYS.find(([v]) => v === s.day_of_week)?.[1]}</b> · {s.start_time}–{s.end_time}
                    <div className="mut text-xs">{s.label}</div>
                  </div>
                  <button type="button" className="btn s r" onClick={() => removeSlot(s.id)}>
                    Remove
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="card">
          <div className="flex items-center justify-between gap-2 mb-3 flex-wrap">
            <h3 className="mb-0">5. Academic Calendar</h3>
            <label className="btn s g cursor-pointer">
              {uploadingCal ? 'Parsing...' : 'Upload PDF / Image / ICS / CSV'}
              <input type="file" accept=".pdf,.png,.jpg,.jpeg,.webp,.ics,.csv" className="hidden" onChange={uploadCalendarFile} />
            </label>
          </div>
          <p className="mut text-xs mb-3">
            Add internal tests, exam windows, submissions, or holidays so your planner adjusts study balance automatically.
          </p>

          <div className="grid gap-2 mb-3">
            <div className="grid sm:grid-cols-2 gap-2">
              <input
                type="text"
                placeholder="Event title (e.g. IA-1 Exam)"
                value={evForm.title}
                onChange={(e) => setEvForm({ ...evForm, title: e.target.value })}
              />
              <select value={evForm.event_type} onChange={(e) => setEvForm({ ...evForm, event_type: e.target.value })}>
                {EVENT_TYPES.map((t) => (
                  <option key={t} value={t}>{t}</option>
                ))}
              </select>
            </div>
            <div className="grid sm:grid-cols-3 gap-2">
              <label className="grid gap-1 text-xs font-semibold">
                Start date
                <input type="date" value={evForm.start_date} onChange={(e) => setEvForm({ ...evForm, start_date: e.target.value })} />
              </label>
              <label className="grid gap-1 text-xs font-semibold">
                End date
                <input type="date" value={evForm.end_date} onChange={(e) => setEvForm({ ...evForm, end_date: e.target.value })} />
              </label>
              <label className="grid gap-1 text-xs font-semibold">
                Subject code (opt)
                <input type="text" placeholder="BCS403" value={evForm.subject_code} onChange={(e) => setEvForm({ ...evForm, subject_code: e.target.value })} />
              </label>
            </div>
            <button type="button" className="btn s" onClick={addEvent}>
              + Add Calendar Event
            </button>
          </div>

          {calReview && (
            <div className="ai mb-3 text-xs">
              <div className="font-bold mb-2">Review extracted calendar events ({calReview.filter((r) => r.valid).length} valid)</div>
              <div className="grid gap-1 max-h-40 overflow-auto mb-2">
                {calReview.map((r, i) => (
                  <div key={i} className="flex justify-between gap-2">
                    <span><b>{r.title || '(untitled)'}</b> · {r.event_type}</span>
                    <span>{r.start_date}</span>
                  </div>
                ))}
              </div>
              <div className="flex gap-2">
                <button type="button" className="btn s" onClick={confirmCalendarReview}>
                  Confirm &amp; Save Events
                </button>
                <button type="button" className="btn s g" onClick={() => setCalReview(null)}>
                  Cancel
                </button>
              </div>
            </div>
          )}

          {!events.length ? (
            <p className="mut text-xs">No academic calendar events saved yet.</p>
          ) : (
            <div className="grid gap-2 max-h-60 overflow-auto pr-1">
              {events.map((ev) => (
                <div key={ev.id} className="clean-row car">
                  <div className="flex-1 min-w-[120px] text-sm">
                    <b>{ev.title}</b>
                    <div className="mut text-xs">
                      {ev.event_type} · {ev.start_date}
                      {ev.end_date && ev.end_date !== ev.start_date ? ` → ${ev.end_date}` : ''}
                    </div>
                  </div>
                  {ev.scope === 'student' && (
                    <button type="button" className="btn s r" onClick={() => removeEvent(ev.id)}>
                      Remove
                    </button>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Bottom Save & Continue */}
      <div className="card lift flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="mb-0">Ready to open Home?</h3>
          <small className="mut">
            Saves your profile, {selectedSkills.length} skill(s), {selectedGoals.length} goal(s), {slots.length} class slot(s), and {events.length} calendar event(s).
          </small>
        </div>
        <button className="btn" disabled={busy}>
          {busy ? 'Saving...' : 'Save Profile & Open Home Page →'}
        </button>
      </div>
    </form>

      {/* Diagnostic Quiz Modal */}
      <Modal open={!!quiz} onClose={() => setQuiz(null)} title={quiz ? `${quiz.skill_name} ${quiz.mode === 'verify' ? 'Verification Quiz' : 'Level Quiz'}` : ''}>
        {quiz && (
          <div className="grid gap-3">
            <div className="flex items-center justify-between gap-2 flex-wrap">
              <span className="clean-chip">{quiz.source || 'AI Generated'}</span>
              <button
                type="button"
                className="btn s g"
                disabled={quizBusy}
                onClick={() => startQuiz(quiz.skill_id, true, quiz.mode)}
              >
                {quizBusy ? 'Generating...' : 'Generate New AI Questions'}
              </button>
            </div>
            {quiz.questions.map((q) => (
              <div key={q.id} className="p-3 border-2 border-[var(--bd)] rounded-lg bg-[var(--bg)] grid gap-2">
                <div className="font-semibold text-sm flex items-center gap-2 flex-wrap">
                  <span className="clean-chip warn">{q.tier || `L${q.level}`}</span>
                  <span>{q.prompt}</span>
                </div>
                {q.q_type === 'mcq' ? (
                  q.options.map((opt) => (
                    <label key={opt} className="flex items-center gap-2 text-sm">
                      <input
                        type="radio"
                        name={`ob-dq-${q.id}`}
                        className="w-4 h-4"
                        checked={quizAns[q.id] === opt}
                        onChange={() => setQuizAns({ ...quizAns, [q.id]: opt })}
                      />
                      {opt}
                    </label>
                  ))
                ) : (
                  <textarea
                    rows={3}
                    placeholder="Write your answer..."
                    value={quizAns[q.id] || ''}
                    onChange={(e) => setQuizAns({ ...quizAns, [q.id]: e.target.value })}
                  />
                )}
              </div>
            ))}
            <button type="button" className="btn" onClick={submitQuiz}>
              Submit Quiz &amp; Allocate Level
            </button>
            {quizResult && (
              <div className="ai text-sm">
                <b>
                  {quizResult.next_step || `Allocated Level: ${quizResult.verified_tier}`} ({quizResult.correct}/{quizResult.total} correct)
                </b>
                {quizResult.feedback.map((f) => (
                  <div key={f.question_id} className="mt-1">
                    {f.correct ? '✓' : '✗'} {f.feedback}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* Add Skill Modal */}
      <Modal open={addSkillOpen} onClose={() => setAddSkillOpen(false)} title="Propose a New Skill">
        <form className="grid gap-3" onSubmit={submitSuggestSkill}>
          <p className="text-xs mut">
            Submit a new skill if it is missing. Once accepted by Admin, all students can see and select it.
          </p>
          <label className="grid gap-1 text-sm font-semibold">
            Skill name
            <input
              type="text"
              required
              placeholder="e.g. FastAPI, Rust, LangChain"
              value={newSkill.name}
              onChange={(e) => setNewSkill({ ...newSkill, name: e.target.value })}
            />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Category
            <input
              type="text"
              placeholder="e.g. Backend, AI/ML, Cloud"
              value={newSkill.category}
              onChange={(e) => setNewSkill({ ...newSkill, category: e.target.value })}
            />
          </label>
          <button className="btn">Submit for Admin Approval</button>
        </form>
      </Modal>

      {/* Add Career Goal Modal */}
      <Modal open={addGoalOpen} onClose={() => setAddGoalOpen(false)} title="Propose a New Career Goal">
        <form className="grid gap-3" onSubmit={submitSuggestGoal}>
          <p className="text-xs mut">
            Submit a new career goal with skills. Once accepted by Admin, all students can see it.
          </p>
          <label className="grid gap-1 text-sm font-semibold">
            Career goal title
            <input
              type="text"
              required
              placeholder="e.g. Robotics Engineer"
              value={newGoal.name}
              onChange={(e) => setNewGoal({ ...newGoal, name: e.target.value })}
            />
          </label>
          <label className="grid gap-1 text-sm font-semibold">
            Description (optional)
            <textarea
              rows={2}
              placeholder="Short description"
              value={newGoal.description}
              onChange={(e) => setNewGoal({ ...newGoal, description: e.target.value })}
            />
          </label>
          <div className="grid gap-1 text-sm font-semibold">
            <span>Skills for this career goal ({newGoal.skill_ids.length} selected)</span>
            <div className="pill-box" style={{ maxHeight: 260, overflowY: 'auto' }}>
              {(skillsData?.skills || []).map((s) => {
                const picked = newGoal.skill_ids.includes(s.id)
                return (
                  <button
                    key={s.id}
                    type="button"
                    className={`branch-pill ${picked ? 'on' : ''}`}
                    onClick={() =>
                      setNewGoal((g) => ({
                        ...g,
                        skill_ids: picked ? g.skill_ids.filter((id) => id !== s.id) : [...g.skill_ids, s.id],
                      }))
                    }
                  >
                    {picked ? '✓ ' : '+ '}
                    {s.name}
                  </button>
                )
              })}
            </div>
          </div>
          <button className="btn">Submit for Admin Approval</button>
        </form>
      </Modal>
    </>
  )
}
