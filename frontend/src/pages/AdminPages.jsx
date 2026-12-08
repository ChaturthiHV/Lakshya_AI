import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { BarChart, Bar as RBar, XAxis, YAxis, Tooltip, ResponsiveContainer } from 'recharts'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Bar, Empty, Modal, Stat, Table } from '../ui'
import { ModuleEditor, downloadText } from './AdminManage'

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
          <div className="card flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="mb-0 text-xl">Admin Control Center</h2>
              <small className="mut">
                Anonymous platform health, curriculum coverage, placement readiness, and pending actions (no student PII is exposed).
              </small>
            </div>
            <div className="flex flex-wrap gap-2">
              <button type="button" className="btn s" onClick={runLinkCheck}>
                Run link checker
              </button>
              <button type="button" className="btn s g" onClick={undoLast}>
                Undo last edit
              </button>
            </div>
          </div>

          <div className="grid md:grid-cols-2 lg:grid-cols-4 gap-4">
            <div className="card grid gap-2 content-between">
              <Stat
                t="Students (anonymous)"
                v={data.counts.students_anonymous}
                d={`Roster: ${data.counts.roster_total ?? data.counts.students_anonymous} · ${data.counts.branches_count ?? 0} branch(es)`}
              />
              <Link className="btn s g w-fit" to="/admin/students">Manage Students &rarr;</Link>
            </div>
            <div className="card grid gap-2 content-between">
              <Stat
                t="Curriculum Coverage"
                v={`${data.curriculum_coverage?.coverage_pct ?? 0}%`}
                d={`${data.curriculum_coverage?.modules_total ?? 0} modules · ${data.curriculum_coverage?.notes_total ?? 0} notes · ${(data.curriculum_coverage?.resources_total ?? 0) + (data.curriculum_coverage?.videos_total ?? 0) + (data.curriculum_coverage?.papers_total ?? 0)} links/videos`}
              />
              <Link className="btn s g w-fit" to="/admin/data">Manage Subjects &rarr;</Link>
            </div>
            <div className="card grid gap-2 content-between">
              <Stat
                t="Placement & Career"
                v={`${data.counts.upcoming_drives} drives`}
                d={`${data.counts.goals_total ?? 0} career goals · ${data.counts.skills_total ?? 0} skills · ${data.counts.projects_total ?? 0} projects`}
              />
              <Link className="btn s g w-fit" to="/admin/career">Manage Career &rarr;</Link>
            </div>
            <div className="card grid gap-2 content-between">
              <Stat
                t="Action Queue"
                v={(data.counts.open_reports || 0) + (data.counts.pending_reviews || 0) + (data.counts.broken_links || 0)}
                d={`${data.counts.open_reports || 0} reports · ${data.counts.pending_reviews || 0} drafts · ${data.counts.broken_links || 0} broken`}
                chipTone={data.counts.broken_links || data.counts.open_reports ? 'bad' : 'ok'}
                chip={data.counts.broken_links || data.counts.open_reports ? 'Action' : 'Clear'}
              />
              <Link className="btn s g w-fit" to="/admin/reports">Open Inbox &rarr;</Link>
            </div>
          </div>

          <div className="grid g2">
            <div className="card grid gap-3">
              <div>
                <h3 className="mb-0">Top Student Skill Gaps (anonymous)</h3>
                <small className="mut">Percentage of active student profiles below proficiency threshold.</small>
              </div>
              <div className="h-[220px]">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={data.common_missing_skills}>
                    <XAxis dataKey="skill" />
                    <YAxis unit="%" />
                    <Tooltip />
                    <RBar dataKey="pct_students" fill="#2f4bff" radius={[4, 4, 0, 0]} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {(data.unknown_jd_skills?.length || 0) > 0 && (
                <div className="pt-2 border-t border-[var(--ln)]">
                  <small className="mut block mb-1 font-semibold">Unmapped terms from student-pasted JDs (consider adding as Skills):</small>
                  <div className="flex flex-wrap gap-1.5">
                    {data.unknown_jd_skills.map((u) => (
                      <span key={u.keyword} className="clean-chip warn">
                        {u.keyword} ({u.mentions})
                      </span>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="card grid gap-3 content-start">
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h3 className="mb-0">Drive Readiness ({data.drive_readiness.length})</h3>
                  <small className="mut">Anonymous CGPA/backlog eligibility vs required skill match.</small>
                </div>
                <Link className="btn s g" to="/admin/career">Drives &rarr;</Link>
              </div>
              {!data.drive_readiness.length && (
                <p className="mut text-sm">No active placement drives yet. Add drives under Career &rarr; Drives.</p>
              )}
              {data.drive_readiness.map((d) => (
                <div key={d.drive_id} className="grid gap-1 pb-2 border-b border-[var(--ln)] last:border-b-0">
                  <div className="flex justify-between gap-2 text-sm">
                    <b>
                      {d.company} · {d.role}
                    </b>
                    <span className="mut">
                      Eligible {d.eligible_pct}% · Ready {d.role_ready_pct}%
                    </span>
                  </div>
                  <Bar pct={d.role_ready_pct} color="var(--ok)" />
                  {d.missing_skills?.length > 0 && (
                    <small className="mut">Key skills: {d.missing_skills.slice(0, 5).join(', ')}</small>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="card grid gap-2">
            <div className="flex items-center justify-between gap-2">
              <div>
                <h3 className="mb-0">Curriculum &amp; Review Priority List</h3>
                <small className="mut">Missing modules, notes, and pending draft approvals across the catalog.</small>
              </div>
              <Link className="btn s g" to="/admin/data">Fix in Content &rarr;</Link>
            </div>
            {!data.todo.length && <p className="mut text-sm mb-0">All subjects, notes, and reviews are covered.</p>}
            <div className="grid md:grid-cols-2 gap-2">
              {data.todo.map((t, i) => (
                <div key={i} className="task car">
                  <span className="dot c" />
                  <span className="flex-1 text-sm">{t.message}</span>
                  <span className="chip">{t.type}</span>
                </div>
              ))}
            </div>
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

  const [branchList, setBranchList] = useState([])
  const blankSub = { branch_ids: [], semester: 4, code: '', name: '', credits: 4, description: '', subject_type: 'Theory', priority: 5, status: 'Published' }
  const [subForm, setSubForm] = useState(blankSub)
  const [editId, setEditId] = useState(null)
  const [paperForm, setPaperForm] = useState({ title: '', drive_url: '', exam_month: 'Dec', exam_year: 2025, raw_text: '' })
  const [paperReview, setPaperReview] = useState(null)
  const [semFilter, setSemFilter] = useState('')
  const [branchFilter, setBranchFilter] = useState('')
  const [searchFilter, setSearchFilter] = useState('')

  const load = async () => {
    if (!user || !['college_admin', 'super_admin'].includes(user.role)) return
    try {
      const [subs, brs] = await Promise.all([
        api('/api/admin/academic/subject-groups?include_deleted=true'),
        api('/api/admin/branches'),
      ])
      setSubjects(subs)
      setBranchList(brs)
    } catch (err) {
      toast(err.message || 'Could not load subjects')
    }
  }

  useEffect(() => {
    load()
  }, [user])

  const exportContent = async () => {
    const r = await api('/api/admin/export/content')
    downloadText(r.filename, r.csv)
  }

  const fixCredits = async () => {
    const r = await api('/api/admin/academic/sync-credits', { method: 'POST' })
    toast(r.changed ? `Corrected credits on ${r.changed} subject(s)` : 'All credits already match the official scheme')
    load()
  }

  const openAdd = () => {
    setEditId(null)
    setSubForm({ ...blankSub, branch_ids: branchList.slice(0, 1).map((b) => b.id) })
    setAddModal(true)
  }

  const openEdit = (r) => {
    setEditId(r.id)
    setSubForm({
      branch_ids: r.branches.map((b) => b.branch_id), semester: r.semester, code: r.code, name: r.name,
      credits: r.credits, description: r.description || '', subject_type: r.subject_type, priority: r.priority ?? 5, status: r.status,
    })
    setAddModal(true)
  }

  const toggleBranch = (id) =>
    setSubForm({ ...subForm, branch_ids: subForm.branch_ids.includes(id) ? subForm.branch_ids.filter((x) => x !== id) : [...subForm.branch_ids, id] })

  const createSub = async (e) => {
    e.preventDefault()
    if (!subForm.branch_ids.length) return toast('Pick at least one branch')
    const body = { ...subForm, semester: Number(subForm.semester), credits: Number(subForm.credits), priority: Number(subForm.priority) || 5 }
    try {
      await api(editId ? `/api/admin/academic/subject-groups/${editId}` : '/api/admin/academic/subject-groups', { method: editId ? 'PUT' : 'POST', body })
      setAddModal(false)
      toast(editId ? 'Subject updated for all its branches' : 'Subject saved')
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const toggleHide = async (r) => {
    const hide = r.status !== 'Hidden'
    await api(`/api/admin/academic/subject-groups/${r.id}/visibility?hide=${hide}`, { method: 'PUT' })
    toast(hide ? 'Subject & its modules/notes hidden' : 'Subject published')
    load()
  }

  const askDelete = async (r) => {
    const dep = await api(`/api/admin/academic/subject-groups/${r.id}/dependents`)
    setDepWarn({ row: r, ...dep })
  }

  const confirmDelete = async (force = false) => {
    try {
      await api(`/api/admin/academic/subject-groups/${depWarn.row.id}`, { method: 'DELETE' })
      setDepWarn(null)
      toast('Soft deleted (restorable for 30 days)')
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const restoreSub = async (id) => {
    await api(`/api/admin/academic/subject-groups/${id}/restore`, { method: 'POST' })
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
            <button type="button" className="btn g s" onClick={exportContent}>Export all (CSV)</button>
            <button type="button" className="btn g s" onClick={fixCredits}>Fix credits</button>
            <label className="btn g s cursor-pointer">
              Import CSV
              <input type="file" accept=".csv" className="hidden" onChange={handleBulkCsv} />
            </label>
            <button type="button" className="btn s" onClick={openAdd}>
              + Add subject
            </button>
          </div>
        </div>

        <div className="card flex flex-wrap gap-2 items-center">
          <input
            type="text"
            className="flex-1 min-w-[200px]"
            placeholder="Filter subjects by code or name..."
            value={searchFilter}
            onChange={(e) => setSearchFilter(e.target.value)}
          />
          <select value={semFilter} onChange={(e) => setSemFilter(e.target.value)}>
            <option value="">All semesters</option>
            {[1, 2, 3, 4, 5, 6, 7, 8].map((s) => (
              <option key={s} value={String(s)}>Sem {s}</option>
            ))}
          </select>
          <select value={branchFilter} onChange={(e) => setBranchFilter(e.target.value)}>
            <option value="">All branches</option>
            {branchList.map((b) => (
              <option key={b.id} value={String(b.id)}>{b.code}</option>
            ))}
          </select>
        </div>

        <Table
          rows={[...subjects]
            .filter((r) => {
              if (semFilter && String(r.semester) !== semFilter) return false
              if (branchFilter && !r.branches.some((b) => String(b.branch_id) === branchFilter)) return false
              if (searchFilter.trim()) {
                const q = searchFilter.trim().toLowerCase()
                if (!r.code.toLowerCase().includes(q) && !r.name.toLowerCase().includes(q)) return false
              }
              return true
            })
            .sort((x, y) => x.semester - y.semester || (y.priority ?? 5) - (x.priority ?? 5) || x.code.localeCompare(y.code))}
          cols={[
            ['Name', (r) => r.name],
            ['Code', (r) => r.code],
            ['Sem', (r) => `Sem ${r.semester}`],
            ['Credits', (r) => r.credits],
            ['Priority', (r) => <span className={`chip ${r.priority >= 8 ? 'bad' : r.priority >= 5 ? 'warn' : 'ok'}`}>{r.priority ?? 5}/10</span>],
            ['Branches', (r) => <span className="flex gap-1 flex-wrap">{r.branches.map((b) => <span key={b.subject_id} className="chip">{b.code}</span>)}</span>],
            ['Modules', (r) => r.modules],
            ['Notes', (r) => r.notes],
            ['Links & Videos', (r) => r.links_total ?? (r.resources || 0) + (r.videos || 0) + (r.papers || 0)],
            ['Status', (r) => <span className={`chip ${r.is_deleted ? 'bad' : r.status === 'Published' ? 'ok' : r.status === 'Draft' ? 'warn' : ''}`}>{r.is_deleted ? 'Deleted' : r.status}</span>],
          ]}
          act={(r) =>
            r.is_deleted ? (
              <button type="button" className="btn s" onClick={() => restoreSub(r.id)}>
                Restore
              </button>
            ) : (
              <>
                <button type="button" className="btn s g" onClick={() => openEdit(r)}>
                  Edit
                </button>
                <button type="button" className="btn s g" onClick={() => setNoteModal(r)}>
                  Modules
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

        <Modal open={addModal} onClose={() => setAddModal(false)} title={editId ? 'Edit Subject' : 'Add Subject'}>
          <form className="grid gap-3" onSubmit={createSub}>
            <input type="text" required placeholder="Subject name" value={subForm.name} onChange={(e) => setSubForm({ ...subForm, name: e.target.value })} />
            <div className="grid grid-cols-2 gap-2">
              <input type="text" required placeholder="Code (e.g. BCS406)" value={subForm.code} onChange={(e) => setSubForm({ ...subForm, code: e.target.value })} />
              <input type="number" min={1} max={8} title="Semester" value={subForm.semester} onChange={(e) => setSubForm({ ...subForm, semester: e.target.value })} />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="col-span-2">
                <small className="mut">Branches that study this subject (one subject, one code)</small>
                <div className="flex flex-wrap gap-3 mt-1">
                  {branchList.map((b) => (
                    <label key={b.id} className="flex items-center gap-1 text-sm">
                      <input type="checkbox" checked={subForm.branch_ids.includes(b.id)} onChange={() => toggleBranch(b.id)} />
                      {b.code}
                    </label>
                  ))}
                </div>
              </div>
              <input type="number" min={0} max={30} title="Credits" placeholder="Credits" className="col-span-2" value={subForm.credits} onChange={(e) => setSubForm({ ...subForm, credits: e.target.value })} />
            </div>
            <select value={subForm.subject_type} onChange={(e) => setSubForm({ ...subForm, subject_type: e.target.value })}>
              <option>Theory</option>
              <option>Lab</option>
              <option>Non-credit</option>
            </select>
            <label className="grid gap-1 text-sm font-semibold">
              Study priority (1 = low, 10 = high). Students see this but cannot change it.
              <select value={subForm.priority} onChange={(e) => setSubForm({ ...subForm, priority: Number(e.target.value) })}>
                {[1, 2, 3, 4, 5, 6, 7, 8, 9, 10].map((n) => (
                  <option key={n} value={n}>{n}{n === 5 ? ' (default)' : ''}</option>
                ))}
              </select>
            </label>
            <textarea rows={3} placeholder="Subject description" value={subForm.description} onChange={(e) => setSubForm({ ...subForm, description: e.target.value })} />
            <select value={subForm.status} onChange={(e) => setSubForm({ ...subForm, status: e.target.value })}>
              <option value="Draft">Draft</option>
              <option value="Published">Published</option>
              <option value="Hidden">Hidden</option>
            </select>
            <button className="btn">{editId ? 'Save changes' : 'Save subject'}</button>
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

        <Modal open={!!noteModal} onClose={() => setNoteModal(null)} title={noteModal ? `${noteModal.name} · Modules` : ''}>
          {noteModal && <ModuleEditor subject={noteModal} onChanged={load} />}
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
  const EMPTY_DRIVE = { company_name: '', domain: '', role: '', jd_text: '', skills: '', other_skills: '', drive_date: '', package_lpa: '', min_cgpa: '', max_backlogs: '', registration_link: '', status: 'Published' }
  const [driveForm, setDriveForm] = useState(EMPTY_DRIVE)
  const [editingDrive, setEditingDrive] = useState(null)
  const [skillForm, setSkillForm] = useState({ name: '', category: 'Technical', estimated_hours_per_level: 10, prerequisite_ids: [] })
  const [goalForm, setGoalForm] = useState({ name: '', description: '', skill_ids: [], required_level: 3 })
  const [editingGoalId, setEditingGoalId] = useState(null)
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

  const splitList = (t) => (t || '').split(/[,;\n]/).map((x) => x.trim()).filter(Boolean)
  const numOrNull = (v) => (v === '' || v == null ? null : Number(v))

  const saveDrive = async (e) => {
    e.preventDefault()
    const body = {
      ...(editingDrive || {}), // keep fields this form does not show (goal, skill links, rounds, ...)
      company_name: driveForm.company_name.trim(),
      domain: driveForm.domain.trim(),
      role: driveForm.role.trim(),
      jd_text: driveForm.jd_text,
      skills_text: splitList(driveForm.skills),
      other_skills_text: splitList(driveForm.other_skills),
      drive_date: driveForm.drive_date || null,
      package_lpa: numOrNull(driveForm.package_lpa),
      min_cgpa: numOrNull(driveForm.min_cgpa),
      max_backlogs: numOrNull(driveForm.max_backlogs),
      registration_link: driveForm.registration_link,
      status: driveForm.status,
    }
    try {
      if (editingDrive) {
        await api(`/api/admin/career/drives/${editingDrive.id}`, { method: 'PUT', body })
        toast('Company updated')
      } else {
        await api('/api/admin/career/drives', { method: 'POST', body })
        toast('Company added')
      }
      cancelDriveEdit()
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const startDriveEdit = (d) => {
    setEditingDrive(d)
    setDriveForm({
      company_name: d.company_name || '',
      domain: d.domain || '',
      role: d.role || '',
      jd_text: d.jd_text || '',
      skills: (d.skills_text || []).join(', '),
      other_skills: (d.other_skills_text || []).join(', '),
      drive_date: d.drive_date || '',
      package_lpa: d.package_lpa ?? '',
      min_cgpa: d.min_cgpa ?? '',
      max_backlogs: d.max_backlogs ?? '',
      registration_link: d.registration_link || '',
      status: d.status === 'Hidden' ? 'Hidden' : 'Published',
    })
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  const cancelDriveEdit = () => {
    setEditingDrive(null)
    setDriveForm(EMPTY_DRIVE)
  }

  const deleteDrive = async (d) => {
    if (!window.confirm(`Delete ${d.company_name} (${d.role})? It can be restored for 30 days.`)) return
    try {
      await api(`/api/admin/career/drives/${d.id}`, { method: 'DELETE' })
    } catch (err) {
      if (err.status === 409 && window.confirm(`${err.message}\n\nDelete anyway?`)) {
        await api(`/api/admin/career/drives/${d.id}?force=true`, { method: 'DELETE' })
      } else {
        toast(err.message)
        return
      }
    }
    if (editingDrive?.id === d.id) cancelDriveEdit()
    toast('Company deleted')
    load()
  }

  const jdToSkills = async (jdText) => {
    const res = await api('/api/admin/career/jd-to-skills-draft', { method: 'POST', body: { jd_text: jdText || 'SQL Python' } })
    toast(`AI Draft skills: ${res.matched_skill_names.join(', ') || 'None'}`)
  }

  const addSkill = async (e) => {
    e.preventDefault()
    try {
      await api('/api/admin/career/skills', {
        method: 'POST',
        body: {
          ...skillForm,
          estimated_hours_per_level: Number(skillForm.estimated_hours_per_level) || 10,
        },
      })
      setSkillForm({ name: '', category: 'Technical', estimated_hours_per_level: 10, prerequisite_ids: [] })
      toast('Skill saved (cycle-checked)')
      await refreshMeta()
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const saveGoal = async (e) => {
    e.preventDefault()
    try {
      const body = {
        name: goalForm.name.trim(),
        description: goalForm.description.trim(),
        skill_reqs: goalForm.skill_ids.map((sid) => ({
          skill_id: Number(sid),
          required_level: Number(goalForm.required_level) || 3,
        })),
      }
      if (editingGoalId) {
        await api(`/api/admin/career/goals/${editingGoalId}`, { method: 'PUT', body })
        toast('Career goal updated!')
      } else {
        await api('/api/admin/career/goals', { method: 'POST', body })
        toast('Career goal created!')
      }
      setEditingGoalId(null)
      setGoalForm({ name: '', description: '', skill_ids: [], required_level: 3 })
      await refreshMeta()
      load()
    } catch (err) {
      toast(err.message)
    }
  }

  const startEditGoal = (g) => {
    setEditingGoalId(g.id)
    setGoalForm({
      name: g.name,
      description: g.description || '',
      skill_ids: (g.skill_reqs || []).map((r) => r.skill_id),
      required_level: g.skill_reqs?.[0]?.required_level || 3,
    })
  }

  const removeGoal = async (id) => {
    if (!window.confirm('Delete this career goal?')) return
    await api(`/api/admin/career/goals/${id}`, { method: 'DELETE' })
    toast('Career goal removed')
    await refreshMeta()
    load()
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
              <form className="card grid gap-2" onSubmit={saveDrive}>
                <h3>{editingDrive ? `Edit on-campus company: ${editingDrive.company_name}` : 'Add on-campus company'}</h3>
                <input type="text" required placeholder="Company name" value={driveForm.company_name} onChange={(e) => setDriveForm({ ...driveForm, company_name: e.target.value })} />
                <input type="text" placeholder="Domain / industry (e.g. IT services, Healthcare tech)" value={driveForm.domain} onChange={(e) => setDriveForm({ ...driveForm, domain: e.target.value })} />
                <input type="text" required placeholder="Job role(s)" value={driveForm.role} onChange={(e) => setDriveForm({ ...driveForm, role: e.target.value })} />
                <textarea rows={4} placeholder="Job description" value={driveForm.jd_text} onChange={(e) => setDriveForm({ ...driveForm, jd_text: e.target.value })} />
                <textarea rows={2} placeholder="Technical skills required (comma separated)" value={driveForm.skills} onChange={(e) => setDriveForm({ ...driveForm, skills: e.target.value })} />
                <textarea rows={2} placeholder="Other skills (comma separated, e.g. communication, aptitude)" value={driveForm.other_skills} onChange={(e) => setDriveForm({ ...driveForm, other_skills: e.target.value })} />
                <label className="text-xs mut">Drive date (optional)</label>
                <input type="date" value={driveForm.drive_date} onChange={(e) => setDriveForm({ ...driveForm, drive_date: e.target.value })} />
                <input type="number" step="0.5" placeholder="Package LPA (blank if unknown)" value={driveForm.package_lpa} onChange={(e) => setDriveForm({ ...driveForm, package_lpa: e.target.value })} />
                <div className="grid grid-cols-2 gap-2">
                  <input type="number" step="0.1" placeholder="Min CGPA" value={driveForm.min_cgpa} onChange={(e) => setDriveForm({ ...driveForm, min_cgpa: e.target.value })} />
                  <input type="number" placeholder="Max backlogs" value={driveForm.max_backlogs} onChange={(e) => setDriveForm({ ...driveForm, max_backlogs: e.target.value })} />
                </div>
                <input type="url" placeholder="Registration link (optional)" value={driveForm.registration_link} onChange={(e) => setDriveForm({ ...driveForm, registration_link: e.target.value })} />
                <select value={driveForm.status} onChange={(e) => setDriveForm({ ...driveForm, status: e.target.value })}>
                  <option value="Published">Visible to students</option>
                  <option value="Hidden">Hidden</option>
                </select>
                <div className="flex flex-wrap gap-2">
                  <button className="btn s">{editingDrive ? 'Save changes' : 'Add company'}</button>
                  {editingDrive && (
                    <button type="button" className="btn s g" onClick={cancelDriveEdit}>
                      Cancel
                    </button>
                  )}
                  <button type="button" className="btn s g" onClick={() => jdToSkills(driveForm.jd_text)}>
                    AI JD to skills
                  </button>
                </div>
              </form>
              <div className="grid g2">
                {data.drives.length === 0 && <div className="card mut">No on-campus companies yet. Add the first one using the form.</div>}
                {data.drives.map((d) => (
                  <div key={d.id} className={`card lift ${editingDrive?.id === d.id ? 'ring-2' : ''}`}>
                    <div className="flex justify-between items-start gap-2">
                      <div>
                        <h3 className="mb-0">{d.company_name}</h3>
                        {d.domain && <small className="mut">{d.domain}</small>}
                      </div>
                      <span className={`chip ${d.status === 'Published' ? 'ok' : 'warn'}`}>{d.status}</span>
                    </div>
                    <p className="text-sm my-2">
                      <b>{d.role}</b>
                      <span className="mut">
                        {' '}
                        · {d.package_lpa ? `₹${d.package_lpa} LPA` : 'Package not listed'} · {d.drive_date || 'Date TBD'}
                      </span>
                    </p>
                    {d.jd_text && <p className="mut text-sm my-2">{d.jd_text}</p>}
                    {(d.skills_text || []).length > 0 && (
                      <div className="my-2">
                        <span className="text-xs font-bold uppercase tracking-wide mut block">Technical skills</span>
                        <div className="flex flex-wrap gap-1 mt-1">
                          {d.skills_text.map((sk) => (
                            <span key={sk} className="chip">
                              {sk}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    {(d.other_skills_text || []).length > 0 && (
                      <div className="my-2">
                        <span className="text-xs font-bold uppercase tracking-wide mut block">Other skills</span>
                        <div className="flex flex-wrap gap-1 mt-1">
                          {d.other_skills_text.map((sk) => (
                            <span key={sk} className="chip ok">
                              {sk}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}
                    <div className="flex flex-wrap gap-2 mt-3">
                      <button type="button" className="btn s" onClick={() => startDriveEdit(d)}>
                        Edit
                      </button>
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
                      <button type="button" className="btn s r" onClick={() => deleteDrive(d)}>
                        Delete
                      </button>
                    </div>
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

              <div className="grid lg:grid-cols-2 gap-6 items-start">
                <form className="card grid gap-2" onSubmit={addSkill}>
                  <h3>Add skill (NetworkX cycle-checked)</h3>
                  <input type="text" required placeholder="Skill name" value={skillForm.name} onChange={(e) => setSkillForm({ ...skillForm, name: e.target.value })} />
                  <div className="grid grid-cols-2 gap-2">
                    <select value={skillForm.category} onChange={(e) => setSkillForm({ ...skillForm, category: e.target.value })}>
                      <option value="Technical">Technical</option>
                      <option value="Tool">Tool / Framework</option>
                      <option value="Core">Core CS</option>
                      <option value="Soft">Soft Skill</option>
                    </select>
                    <input
                      type="number"
                      min="1"
                      max="100"
                      title="Hours per level"
                      placeholder="Hours / level"
                      value={skillForm.estimated_hours_per_level}
                      onChange={(e) => setSkillForm({ ...skillForm, estimated_hours_per_level: e.target.value })}
                    />
                  </div>
                  <small className="mut">Optional prerequisites (Ctrl/Cmd+Click to select multiple):</small>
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

                <form className="card grid gap-2" onSubmit={saveGoal}>
                  <h3>{editingGoalId ? 'Edit Career Goal' : 'Add Career Goal'}</h3>
                  <input type="text" required placeholder="Goal name (e.g. Cloud & DevOps Engineer)" value={goalForm.name} onChange={(e) => setGoalForm({ ...goalForm, name: e.target.value })} />
                  <textarea rows={2} placeholder="Short career goal description" value={goalForm.description} onChange={(e) => setGoalForm({ ...goalForm, description: e.target.value })} />
                  <div className="grid grid-cols-[1fr_140px] gap-2 items-center">
                    <small className="mut">Required skills for this goal (Ctrl/Cmd+Click):</small>
                    <label className="text-xs font-semibold flex items-center gap-1">
                      Req. Level
                      <select value={goalForm.required_level} onChange={(e) => setGoalForm({ ...goalForm, required_level: Number(e.target.value) })}>
                        {[1, 2, 3, 4, 5].map((lvl) => (
                          <option key={lvl} value={lvl}>L{lvl}</option>
                        ))}
                      </select>
                    </label>
                  </div>
                  <select
                    multiple
                    value={goalForm.skill_ids}
                    onChange={(e) => setGoalForm({ ...goalForm, skill_ids: [...e.target.selectedOptions].map((o) => Number(o.value)) })}
                  >
                    {data.skills.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.category})
                      </option>
                    ))}
                  </select>
                  <div className="flex gap-2">
                    <button className="btn s">{editingGoalId ? 'Update career goal' : 'Save career goal'}</button>
                    {editingGoalId && (
                      <button
                        type="button"
                        className="btn s g"
                        onClick={() => {
                          setEditingGoalId(null)
                          setGoalForm({ name: '', description: '', skill_ids: [], required_level: 3 })
                        }}
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </form>
              </div>

              <div className="grid lg:grid-cols-2 gap-6 items-start">
                <Table
                  rows={data.skills}
                  cols={[
                    ['Skill', (r) => r.name],
                    ['Category', (r) => r.category],
                    ['Prereqs', (r) => r.prerequisite_ids.length],
                    ['Status', (r) => <span className={`clean-chip ${r.status === 'Published' ? 'ok' : 'warn'}`}>{r.status}</span>],
                  ]}
                />
                <Table
                  rows={data.goals}
                  cols={[
                    ['Career Goal', (r) => r.name],
                    ['Skills', (r) => r.skill_reqs?.length || 0],
                    ['Status', (r) => <span className={`clean-chip ${r.status === 'Published' ? 'ok' : 'warn'}`}>{r.status}</span>],
                  ]}
                  act={(g) => (
                    <>
                      <button type="button" className="btn s g" onClick={() => startEditGoal(g)}>
                        Edit
                      </button>
                      <button type="button" className="btn s r" onClick={() => removeGoal(g.id)}>
                        Delete
                      </button>
                    </>
                  )}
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
  const [filter, setFilter] = useState('all')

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

  const visibleReports = filter === 'all' ? reports : reports.filter((r) => r.status === filter)

  return (
    <AdminGuard>
      <div className="card grid gap-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="mb-0">Student Reports &amp; Requests Inbox</h3>
            <small className="mut">
              Collects &ldquo;This is wrong&rdquo; flags (AI answers, broken Drive/YouTube links, incorrect notes) plus student requests for new skills or career goals.
            </small>
          </div>
          <div className="flex gap-1.5">
            {['all', 'open', 'resolved'].map((f) => (
              <button key={f} type="button" className={`btn s ${filter === f ? '' : 'g'}`} onClick={() => setFilter(f)}>
                {f === 'all' ? `All (${reports.length})` : f === 'open' ? `Open (${reports.filter((r) => r.status === 'open').length})` : `Resolved (${reports.filter((r) => r.status === 'resolved').length})`}
              </button>
            ))}
          </div>
        </div>
        {!visibleReports.length && <p className="mut text-sm mb-0">No reports in this view.</p>}
        {visibleReports.map((r) => (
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
