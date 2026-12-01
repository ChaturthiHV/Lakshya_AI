import { useEffect, useState } from 'react'
import { BarChart, Bar as RBar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, Empty, Modal, Stat, Table } from '../ui'

function AdminGuard({ children }) {
  const { user } = useApp()
  if (!user || !['college_admin', 'super_admin'].includes(user.role)) {
    return (
      <Empty
        t="Admin access required"
        d="Sign in with an admin account to manage content."
      />
    )
  }
  return children
}

export function AdminOverviewPage() {
  const { user, toast } = useApp()
  const [data, setData] = useState(null)

  const load = async () => {
    if (!user || !['college_admin', 'super_admin'].includes(user.role)) return
    const res = await api('/api/admin/overview')
    setData(res)
  }

  useEffect(() => {
    load()
  }, [user])

  const runLinkCheck = async () => {
    const res = await api('/api/admin/link-checker', { method: 'POST' })
    toast(`Checked ${res.checked} link(s): ${res.broken_count} broken`)
    load()
  }

  const undoLast = async () => {
    const res = await api('/api/admin/history/undo-last', { method: 'POST' })
    toast(res.undone ? `Undid last edit on ${res.table_name}` : res.message)
    load()
  }

  return (
    <AdminGuard>
      {!data ? (
        <div className="card">Loading anonymous analytics...</div>
      ) : (
        <div className="grid gap-6">
          <div className="grid g3">
            <Stat t="Students (anonymous)" v={data.counts.students_anonymous} d="Counts only — never names" />
            <Stat t="Upcoming drives" v={data.counts.upcoming_drives} d="" />
            <Stat t="Pending reviews" v={data.counts.pending_reviews} d="Draft quiz & exam items" />
            <Stat t="Broken links" v={data.counts.broken_links} d="Drive, YouTube & courses" chipTone="bad" chip={data.counts.broken_links ? 'Check' : 'OK'} />
          </div>

          <div className="flex flex-wrap gap-2">
            <button type="button" className="btn s" onClick={runLinkCheck}>
              Run link checker
            </button>
            <button type="button" className="btn s g" onClick={undoLast}>
              Undo last admin edit
            </button>
          </div>

          <div className="grid g2">
            <div className="card">
              <h3>Most common missing skills (anonymous)</h3>
              <div className="h-[220px] my-2">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.common_missing_skills}>
                    <XAxis dataKey="skill" />
                    <YAxis unit="%" />
                    <Tooltip />
                    <RBar dataKey="pct_students" fill="#2f4bff" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              <small className="mut">Counts and percentages only. Admins never see an individual student profile.</small>
            </div>

            <div className="card">
              <h3>To-do & coverage list</h3>
              {!data.todo.length && <p className="mut text-sm">All subjects, notes, and reviews are covered.</p>}
              {data.todo.map((t, i) => (
                <div key={i} className="task car">
                  <span className="dot c" />
                  <span className="flex-1 text-sm">{t.message}</span>
                  <span className="chip">{t.type}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="card">
            <h3>Drive readiness (anonymous %)</h3>
            {data.drive_readiness.map((d) => (
              <div key={d.drive_id} className="mb-3">
                <div className="flex justify-between text-sm">
                  <b>
                    {d.company} · {d.role}
                  </b>
                  <span className="mut">
                    Eligible: {d.eligible_pct}% · Role-ready: {d.role_ready_pct}%
                  </span>
                </div>
                <Bar pct={d.role_ready_pct} color="var(--ok)" />
              </div>
            ))}
          </div>
        </div>
      )}
    </AdminGuard>
  )
}

export function AdminContentPage() {
  const { user, meta, toast } = useApp()
  const [subjects, setSubjects] = useState([])
  const [addModal, setAddModal] = useState(false)
  const [noteModal, setNoteModal] = useState(null)
  const [paperModal, setPaperModal] = useState(null)
  const [csvDryRun, setCsvDryRun] = useState(null)
  const [depWarn, setDepWarn] = useState(null)

  const [subForm, setSubForm] = useState({ scheme_id: 1, branch_id: 1, semester: 4, code: '', name: '', credits: 4, subject_type: 'Theory', status: 'Published' })
  const [modForm, setModForm] = useState({ module_number: 1, title: '', description: '' })
  const [noteForm, setNoteForm] = useState({ module_id: '', title: '', drive_url: '', extracted_text: '' })
  const [ytForm, setYtForm] = useState({ module_id: '', title: '', url: '' })
  const [paperForm, setPaperForm] = useState({ title: '', drive_url: '', exam_month: 'Dec', exam_year: 2025, raw_text: '' })
  const [paperReview, setPaperReview] = useState(null)

  const load = async () => {
    if (!user || !['college_admin', 'super_admin'].includes(user.role)) return
    const rows = await api('/api/admin/academic/subjects?include_deleted=true')
    setSubjects(rows)
  }

  useEffect(() => {
    load()
  }, [user])

  const createSub = async (e) => {
    e.preventDefault()
    await api('/api/admin/academic/subjects', {
      method: 'POST',
      body: { ...subForm, scheme_id: Number(subForm.scheme_id), branch_id: Number(subForm.branch_id), semester: Number(subForm.semester), credits: Number(subForm.credits) },
    })
    setAddModal(false)
    toast('Subject saved')
    load()
  }

  const toggleHide = async (r) => {
    const hide = r.status !== 'Hidden'
    await api(`/api/admin/academic/subjects/${r.id}/visibility?hide=${hide}`, { method: 'PUT' })
    toast(hide ? 'Subject & its modules/notes hidden' : 'Subject published')
    load()
  }

  const askDelete = async (r) => {
    const dep = await api(`/api/admin/dependents/subjects/${r.id}`)
    setDepWarn({ row: r, ...dep })
  }

  const confirmDelete = async (force = false) => {
    try {
      await api(`/api/admin/academic/subjects/${depWarn.row.id}?force=${force}`, { method: 'DELETE' })
      setDepWarn(null)
      toast('Soft deleted (restorable for 30 days)')
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const restoreSub = async (id) => {
    await api(`/api/admin/academic/subjects/${id}/restore`, { method: 'POST' })
    toast('Subject restored')
    load()
  }

  const handleBulkCsv = async (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    const fd = new FormData()
    fd.append('file', f)
    const res = await api('/api/admin/academic/subjects/bulk-csv-dry-run', { method: 'POST', body: fd })
    setCsvDryRun(res)
  }

  const confirmCsv = async () => {
    const rows = csvDryRun.valid_rows.map((r) => ({ ...r, scheme_id: meta.schemes[0]?.id || 1, branch_id: meta.branches[0]?.id || 1, status: 'Published' }))
    const res = await api('/api/admin/academic/subjects/bulk-csv-confirm', { method: 'POST', body: rows })
    setCsvDryRun(null)
    toast(`Imported ${res.created} subject(s)`)
    load()
  }

  const addModule = async (e) => {
    e.preventDefault()
    await api('/api/admin/academic/modules', {
      method: 'POST',
      body: { subject_id: noteModal.id, module_number: Number(modForm.module_number), title: modForm.title, description: modForm.description },
    })
    setModForm({ module_number: 1, title: '', description: '' })
    toast('Module added')
    load()
  }

  const addNote = async (e) => {
    e.preventDefault()
    await api('/api/admin/academic/notes', {
      method: 'POST',
      body: { subject_id: noteModal.id, module_id: Number(noteForm.module_id || noteModal.modules[0]?.id), title: noteForm.title, drive_url: noteForm.drive_url, extracted_text: noteForm.extracted_text },
    })
    setNoteForm({ module_id: '', title: '', drive_url: '', extracted_text: '' })
    toast('Drive note saved (preview ready)')
    load()
  }

  const addYT = async (e) => {
    e.preventDefault()
    await api('/api/admin/academic/youtube', {
      method: 'POST',
      body: { subject_id: noteModal.id, module_id: ytForm.module_id ? Number(ytForm.module_id) : null, title: ytForm.title, url: ytForm.url },
    })
    setYtForm({ module_id: '', title: '', url: '' })
    toast('YouTube reference saved')
    load()
  }

  const extractPaper = async (e) => {
    e.preventDefault()
    const res = await api('/api/admin/academic/question-papers', {
      method: 'POST',
      body: { subject_id: paperModal.id, ...paperForm, exam_year: Number(paperForm.exam_year) },
    })
    const rev = await api(`/api/admin/academic/question-papers/${res.paper_id}/review`)
    setPaperReview(rev)
    toast(`Extracted ${res.extracted_draft_count} draft question(s) for review`)
  }

  const approvePaper = async (paperId) => {
    await api(`/api/admin/academic/question-papers/${paperId}/approve`, { method: 'POST' })
    toast('Question paper & mapped questions published!')
    setPaperReview(null)
    setPaperModal(null)
    load()
  }

  return (
    <AdminGuard>
      <div className="grid gap-6">
        <div className="card flex flex-wrap justify-between items-center gap-3">
          <div>
            <h3 className="mb-0">Subjects, modules, Drive notes & question papers</h3>
            <small className="mut">Add, edit, hide (cascades), soft-delete (30 days), or bulk import CSV with dry-run.</small>
          </div>
          <div className="flex flex-wrap gap-2 items-center">
            <label className="btn g s cursor-pointer">
              Import CSV
              <input type="file" accept=".csv" className="hidden" onChange={handleBulkCsv} />
            </label>
            <button type="button" className="btn s" onClick={() => setAddModal(true)}>
              + Add subject
            </button>
          </div>
        </div>

        <Table
          rows={subjects}
          cols={[
            ['Name', (r) => r.name],
            ['Code', (r) => r.code],
            ['Sem', (r) => `Sem ${r.semester}`],
            ['Modules', (r) => r.modules.length],
            ['Status', (r) => <span className={`chip ${r.is_deleted ? 'bad' : r.status === 'Published' ? 'ok' : r.status === 'Draft' ? 'warn' : ''}`}>{r.is_deleted ? 'Deleted' : r.status}</span>],
          ]}
          act={(r) =>
            r.is_deleted ? (
              <button type="button" className="btn s" onClick={() => restoreSub(r.id)}>
                Restore
              </button>
            ) : (
              <>
                <button type="button" className="btn s g" onClick={() => setNoteModal(r)}>
                  Modules & notes
                </button>
                <button type="button" className="btn s g" onClick={() => { setPaperModal(r); setPaperReview(null) }}>
                  Papers
                </button>
                <button type="button" className="btn s g" onClick={() => toggleHide(r)}>
                  {r.status === 'Hidden' ? 'Show' : 'Hide'}
                </button>
                <button type="button" className="btn s r" onClick={() => askDelete(r)}>
                  Delete
                </button>
              </>
            )
          }
        />

        <Modal open={addModal} onClose={() => setAddModal(false)} title="Add Subject">
          <form className="grid gap-3" onSubmit={createSub}>
            <input type="text" required placeholder="Subject name" value={subForm.name} onChange={(e) => setSubForm({ ...subForm, name: e.target.value })} />
            <div className="grid grid-cols-2 gap-2">
              <input type="text" required placeholder="Code (e.g. BCS406)" value={subForm.code} onChange={(e) => setSubForm({ ...subForm, code: e.target.value })} />
              <input type="number" min={1} max={8} value={subForm.semester} onChange={(e) => setSubForm({ ...subForm, semester: e.target.value })} />
            </div>
            <select value={subForm.status} onChange={(e) => setSubForm({ ...subForm, status: e.target.value })}>
              <option value="Draft">Save as Draft</option>
              <option value="Published">Publish now</option>
            </select>
            <button className="btn">Save subject</button>
          </form>
        </Modal>

        <Modal open={!!depWarn} onClose={() => setDepWarn(null)} title={depWarn ? `Delete ${depWarn.row.name}?` : ''}>
          {depWarn && (
            <div className="grid gap-3">
              <p className="text-sm">{depWarn.has_dependents ? depWarn.warning : 'No active dependents found.'}</p>
              <p className="mut text-xs">{depWarn.recommendation}</p>
              <div className="flex gap-2">
                <button type="button" className="btn g" onClick={() => { toggleHide(depWarn.row); setDepWarn(null) }}>
                  Hide instead
                </button>
                <button type="button" className="btn r" onClick={() => confirmDelete(true)}>
                  Soft delete (30 days)
                </button>
              </div>
            </div>
          )}
        </Modal>

        <Modal open={!!csvDryRun} onClose={() => setCsvDryRun(null)} title="CSV Bulk Import Dry-Run">
          {csvDryRun && (
            <div className="grid gap-3">
              <p className="text-sm">Valid rows: <b>{csvDryRun.valid_rows.length}</b> · Errors: <b>{csvDryRun.errors.length}</b></p>
              {csvDryRun.errors.map((er, i) => <div key={i} className="text-xs text-[var(--bad)]">{er}</div>)}
              <button type="button" className="btn" onClick={confirmCsv} disabled={!csvDryRun.valid_rows.length}>
                Confirm import
              </button>
            </div>
          )}
        </Modal>

        <Modal open={!!noteModal} onClose={() => setNoteModal(null)} title={noteModal ? `${noteModal.name} · Modules, Drive Notes & YouTube` : ''}>
          {noteModal && (
            <div className="grid gap-4">
              <form className="grid gap-2 p-3 border border-[var(--bd)] rounded-lg" onSubmit={addModule}>
                <b className="text-sm">Add Module</b>
                <div className="grid grid-cols-[80px_1fr] gap-2">
                  <input type="number" min={1} max={10} value={modForm.module_number} onChange={(e) => setModForm({ ...modForm, module_number: e.target.value })} />
                  <input type="text" required placeholder="Module title" value={modForm.title} onChange={(e) => setModForm({ ...modForm, title: e.target.value })} />
                </div>
                <button className="btn s">Add module</button>
              </form>

              <form className="grid gap-2 p-3 border border-[var(--bd)] rounded-lg" onSubmit={addNote}>
                <b className="text-sm">Add Google Drive Note (Set sharing to Anyone with the link)</b>
                <select value={noteForm.module_id} onChange={(e) => setNoteForm({ ...noteForm, module_id: e.target.value })}>
                  {noteModal.modules.map((m) => <option key={m.id} value={m.id}>Module {m.module_number}: {m.title}</option>)}
                </select>
                <input type="text" required placeholder="Note title" value={noteForm.title} onChange={(e) => setNoteForm({ ...noteForm, title: e.target.value })} />
                <input type="text" required placeholder="Paste Google Drive link or file ID" value={noteForm.drive_url} onChange={(e) => setNoteForm({ ...noteForm, drive_url: e.target.value })} />
                <textarea rows={2} placeholder="Extracted text for AI (optional)" value={noteForm.extracted_text} onChange={(e) => setNoteForm({ ...noteForm, extracted_text: e.target.value })} />
                <button className="btn s">Save Drive note</button>
              </form>

              <form className="grid gap-2 p-3 border border-[var(--bd)] rounded-lg" onSubmit={addYT}>
                <b className="text-sm">Add YouTube Reference</b>
                <input type="text" required placeholder="Video title" value={ytForm.title} onChange={(e) => setYtForm({ ...ytForm, title: e.target.value })} />
                <input type="text" required placeholder="YouTube URL" value={ytForm.url} onChange={(e) => setYtForm({ ...ytForm, url: e.target.value })} />
                <button className="btn s">Save YouTube link</button>
              </form>
            </div>
          )}
        </Modal>

        <Modal open={!!paperModal} onClose={() => setPaperModal(null)} title={paperModal ? `${paperModal.name} · Question Paper Review` : ''}>
          {paperModal && (
            <div className="grid gap-3">
              {!paperReview ? (
                <form className="grid gap-2" onSubmit={extractPaper}>
                  <input type="text" required placeholder="Paper title (e.g. VTU Dec 2025)" value={paperForm.title} onChange={(e) => setPaperForm({ ...paperForm, title: e.target.value })} />
                  <input type="text" required placeholder="Google Drive link" value={paperForm.drive_url} onChange={(e) => setPaperForm({ ...paperForm, drive_url: e.target.value })} />
                  <textarea rows={4} placeholder="Paste paper text to extract & map questions to modules..." value={paperForm.raw_text} onChange={(e) => setPaperForm({ ...paperForm, raw_text: e.target.value })} />
                  <button className="btn s">Extract & review questions</button>
                </form>
              ) : (
                <div className="grid gap-3">
                  <iframe title="Paper preview" src={paperReview.paper.preview_url} className="w-full h-44 border border-[var(--bd)] rounded" />
                  <div>
                    <b className="text-sm">Extracted Draft Questions ({paperReview.questions.length})</b>
                    {paperReview.questions.map((q) => (
                      <div key={q.id} className="text-xs p-2 border border-[var(--ln)] rounded mt-1">
                        Q{q.q_number}{q.part} [{q.marks}M] · {q.topic}: {q.text}
                      </div>
                    ))}
                  </div>
                  <button type="button" className="btn" onClick={() => approvePaper(paperReview.paper.id)}>
                    Approve & publish to students
                  </button>
                </div>
              )}
            </div>
          )}
        </Modal>
      </div>
    </AdminGuard>
  )
}

export function AdminCareerPage() {
  const { user, refreshMeta, toast } = useApp()
  const [tab, setTab] = useState(0)
  const [data, setData] = useState(null)
  const [calEvents, setCalEvents] = useState([])
  const [driveForm, setDriveForm] = useState({ company_name: '', role: '', drive_date: '', package_lpa: '', registration_link: '', jd_text: '', status: 'Published' })
  const [skillForm, setSkillForm] = useState({ name: '', category: 'Technical', prerequisite_ids: [] })
  const [calForm, setCalForm] = useState({ title: '', event_type: 'holiday', start_date: '', end_date: '' })

  const load = async () => {
    if (!user || !['college_admin', 'super_admin'].includes(user.role)) return
    const [c, cal] = await Promise.all([api('/api/admin/career/all'), api('/api/admin/calendar')])
    setData(c)
    setCalEvents(cal)
  }

  useEffect(() => {
    load()
  }, [user])

  const addDrive = async (e) => {
    e.preventDefault()
    await api('/api/admin/career/drives', {
      method: 'POST',
      body: { ...driveForm, package_lpa: driveForm.package_lpa ? Number(driveForm.package_lpa) : null },
    })
    setDriveForm({ company_name: '', role: '', drive_date: '', package_lpa: '', registration_link: '', jd_text: '', status: 'Published' })
    toast('Drive saved')
    load()
  }

  const jdToSkills = async (jdText) => {
    const res = await api('/api/admin/career/jd-to-skills-draft', { method: 'POST', body: { jd_text: jdText || 'SQL Python' } })
    toast(`AI Draft skills: ${res.matched_skill_names.join(', ') || 'None'}`)
  }

  const addSkill = async (e) => {
    e.preventDefault()
    try {
      await api('/api/admin/career/skills', { method: 'POST', body: skillForm })
      setSkillForm({ name: '', category: 'Technical', prerequisite_ids: [] })
      toast('Skill saved (cycle-checked)')
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const reviewSkill = async (id, st) => {
    await api(`/api/admin/career/skills/${id}/review?status_val=${st}`, { method: 'PUT' })
    toast(st === 'Published' ? 'Skill accepted & visible to all students!' : 'Skill request rejected')
    await refreshMeta()
    load()
  }

  const reviewGoal = async (id, st) => {
    await api(`/api/admin/career/goals/${id}/review?status_val=${st}`, { method: 'PUT' })
    toast(st === 'Published' ? 'Career goal accepted & visible to all students!' : 'Career goal request rejected')
    await refreshMeta()
    load()
  }

  const reviewQuiz = async (id, st) => {
    await api(`/api/admin/career/diagnostic-questions/${id}/status?status_val=${st}`, { method: 'PUT' })
    toast(`Diagnostic question marked ${st}`)
    load()
  }

  const publishCalEvent = async (e) => {
    e.preventDefault()
    await api('/api/admin/calendar/publish', { method: 'POST', body: { events: [calForm] } })
    setCalForm({ title: '', event_type: 'holiday', start_date: '', end_date: '' })
    toast('College calendar published & students notified')
    load()
  }

  return (
    <AdminGuard>
      {!data ? (
        <div className="card">Loading career admin...</div>
      ) : (
        <div className="grid gap-6">
          <div className="tabs">
            {['Drives', 'Skills & goals', 'Quiz review', 'Courses & job feed', 'College calendar'].map((t, i) => (
              <button key={t} type="button" className={tab === i ? 'on' : ''} onClick={() => setTab(i)}>
                {t}
              </button>
            ))}
          </div>

          {tab === 0 && (
            <div className="grid lg:grid-cols-[320px_1fr] gap-6 items-start">
              <form className="card grid gap-2" onSubmit={addDrive}>
                <h3>Add on-campus drive</h3>
                <input type="text" required placeholder="Company name" value={driveForm.company_name} onChange={(e) => setDriveForm({ ...driveForm, company_name: e.target.value })} />
                <input type="text" required placeholder="Role" value={driveForm.role} onChange={(e) => setDriveForm({ ...driveForm, role: e.target.value })} />
                <input type="date" value={driveForm.drive_date} onChange={(e) => setDriveForm({ ...driveForm, drive_date: e.target.value })} />
                <input type="number" step="0.5" placeholder="Package LPA (blank if unknown)" value={driveForm.package_lpa} onChange={(e) => setDriveForm({ ...driveForm, package_lpa: e.target.value })} />
                <textarea rows={3} placeholder="JD text" value={driveForm.jd_text} onChange={(e) => setDriveForm({ ...driveForm, jd_text: e.target.value })} />
                <div className="flex gap-2">
                  <button className="btn s">Save drive</button>
                  <button type="button" className="btn s g" onClick={() => jdToSkills(driveForm.jd_text)}>
                    AI JD to skills
                  </button>
                </div>
              </form>
              <div className="grid g2">
                {data.drives.map((d) => (
                  <div key={d.id} className="card lift">
                    <div className="flex justify-between">
                      <h3 className="mb-0">{d.company_name}</h3>
                      <span className={`chip ${d.status === 'Published' ? 'ok' : 'warn'}`}>{d.status}</span>
                    </div>
                    <p className="mut text-sm my-2">
                      {d.role} · {d.package_lpa ? `₹${d.package_lpa} LPA` : 'Not listed'} · {d.drive_date || 'Date TBD'}
                    </p>
                    <button
                      type="button"
                      className="btn s g"
                      onClick={async () => {
                        await api(`/api/admin/career/drives/${d.id}/visibility?hide=${d.status !== 'Hidden'}`, { method: 'PUT' })
                        load()
                      }}
                    >
                      {d.status === 'Hidden' ? 'Show' : 'Hide'}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}

          {tab === 1 && (
            <div className="grid gap-6">
              {(() => {
                const pendingSkills = data.skills.filter((s) => s.status === 'Draft')
                const pendingGoals = data.goals.filter((g) => g.status === 'Draft')
                if (!pendingSkills.length && !pendingGoals.length) return null
                return (
                  <div className="card">
                    <h3>Pending student requests ({pendingSkills.length + pendingGoals.length})</h3>
                    <div className="grid gap-2">
                      {pendingSkills.map((s) => (
                        <div key={`ps-${s.id}`} className="clean-row">
                          <div>
                            <b>Skill: {s.name}</b>
                            <div className="mut text-xs">Category: {s.category}</div>
                          </div>
                          <div className="flex gap-2">
                            <button type="button" className="btn s" onClick={() => reviewSkill(s.id, 'Published')}>
                              Accept &amp; Publish
                            </button>
                            <button type="button" className="btn s r" onClick={() => reviewSkill(s.id, 'Hidden')}>
                              Reject
                            </button>
                          </div>
                        </div>
                      ))}
                      {pendingGoals.map((g) => (
                        <div key={`pg-${g.id}`} className="clean-row car">
                          <div>
                            <b>Career Goal: {g.name}</b>
                            <div className="mut text-xs">
                              {g.description || 'No description'} · {g.skill_reqs?.length || 0} skill(s) linked
                            </div>
                          </div>
                          <div className="flex gap-2">
                            <button type="button" className="btn s" onClick={() => reviewGoal(g.id, 'Published')}>
                              Accept &amp; Publish
                            </button>
                            <button type="button" className="btn s r" onClick={() => reviewGoal(g.id, 'Hidden')}>
                              Reject
                            </button>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )
              })()}

              <div className="grid lg:grid-cols-[320px_1fr] gap-6 items-start">
                <form className="card grid gap-2" onSubmit={addSkill}>
                  <h3>Add skill (NetworkX cycle-checked)</h3>
                  <input type="text" required placeholder="Skill name" value={skillForm.name} onChange={(e) => setSkillForm({ ...skillForm, name: e.target.value })} />
                  <select
                    multiple
                    value={skillForm.prerequisite_ids}
                    onChange={(e) => setSkillForm({ ...skillForm, prerequisite_ids: [...e.target.selectedOptions].map((o) => Number(o.value)) })}
                  >
                    {data.skills.map((s) => (
                      <option key={s.id} value={s.id}>
                        Prereq: {s.name}
                      </option>
                    ))}
                  </select>
                  <button className="btn s">Save skill</button>
                </form>
                <Table
                  rows={data.skills}
                  cols={[
                    ['Skill', (r) => r.name],
                    ['Category', (r) => r.category],
                    ['Prerequisites', (r) => r.prerequisite_ids.length],
                    ['Status', (r) => <span className={`clean-chip ${r.status === 'Published' ? 'ok' : 'warn'}`}>{r.status}</span>],
                  ]}
                />
              </div>
            </div>
          )}

          {tab === 2 && (
            <div className="card">
              <h3>Diagnostic quiz review (Draft → Published)</h3>
              {data.diagnostic_questions.map((q) => (
                <div key={q.id} className="task">
                  <div className="flex-1">
                    <b>L{q.level} ({q.q_type})</b>: {q.prompt}
                  </div>
                  <span className={`chip ${q.status === 'Published' ? 'ok' : 'warn'}`}>{q.status}</span>
                  <button type="button" className="btn s" onClick={() => reviewQuiz(q.id, 'Published')}>
                    Approve
                  </button>
                  <button type="button" className="btn s g" onClick={() => reviewQuiz(q.id, 'Hidden')}>
                    Hide
                  </button>
                </div>
              ))}
            </div>
          )}

          {tab === 3 && (
            <div className="grid gap-4">
              <div className="card">
                <h3>Adzuna Job Feed Settings</h3>
                <p className="text-sm mut">
                  Goals tracked: {data.job_feed_settings.goals.join(', ')} · Monthly API calls remaining:{' '}
                  <b>{data.job_feed_settings.calls_remaining}</b>
                </p>
              </div>
              <Table
                rows={data.courses}
                cols={[
                  ['Course', (r) => r.title],
                  ['Platform', (r) => r.platform],
                  ['Hours', (r) => r.duration_hours],
                  ['Link', (r) => <span className={`chip ${r.link_healthy ? 'ok' : 'bad'}`}>{r.link_healthy ? 'Healthy' : 'Broken'}</span>],
                ]}
              />
            </div>
          )}

          {tab === 4 && (
            <div className="grid lg:grid-cols-[320px_1fr] gap-6 items-start">
              <form className="card grid gap-2" onSubmit={publishCalEvent}>
                <h3>Publish college calendar event</h3>
                <input type="text" required placeholder="Title" value={calForm.title} onChange={(e) => setCalForm({ ...calForm, title: e.target.value })} />
                <select value={calForm.event_type} onChange={(e) => setCalForm({ ...calForm, event_type: e.target.value })}>
                  <option value="holiday">holiday</option>
                  <option value="internal test">internal test</option>
                  <option value="theory exam">theory exam</option>
                  <option value="submission">submission</option>
                </select>
                <input type="date" required value={calForm.start_date} onChange={(e) => setCalForm({ ...calForm, start_date: e.target.value, end_date: e.target.value })} />
                <button className="btn s">Publish & notify students</button>
              </form>
              <Table
                rows={calEvents}
                cols={[
                  ['Event', (r) => r.title],
                  ['Type', (r) => r.event_type],
                  ['Start', (r) => r.start_date],
                  ['Status', (r) => r.status],
                ]}
              />
            </div>
          )}
        </div>
      )}
    </AdminGuard>
  )
}

export function AdminReportsPage() {
  const { user, toast } = useApp()
  const [reports, setReports] = useState([])

  const load = async () => {
    if (!user || !['college_admin', 'super_admin'].includes(user.role)) return
    setReports(await api('/api/admin/reports'))
  }

  useEffect(() => {
    load()
  }, [user])

  const resolve = async (id) => {
    await api(`/api/admin/reports/${id}/resolve`, { method: 'PUT' })
    toast('Report resolved')
    load()
  }

  return (
    <AdminGuard>
      <div className="card">
        <h3>Student reports inbox</h3>
        {!reports.length && <p className="mut text-sm">No reports yet.</p>}
        {reports.map((r) => (
          <div key={r.id} className="task">
            <span className="dot" style={{ background: r.status === 'open' ? 'var(--bad)' : 'var(--ok)' }} />
            <div className="flex-1">
              <b>{r.summary}</b>
              <small className="mut block">
                {r.target_type} · {r.details || 'Flagged by student'}
              </small>
            </div>
            <span className={`chip ${r.status === 'open' ? 'bad' : 'ok'}`}>{r.status}</span>
            {r.status === 'open' && (
              <button type="button" className="btn s" onClick={() => resolve(r.id)}>
                Resolve
              </button>
            )}
          </div>
        ))}
      </div>
    </AdminGuard>
  )
}
