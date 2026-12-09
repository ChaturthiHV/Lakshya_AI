import { useEffect, useState } from 'react'
import { api } from '../api'
import { useApp } from '../context/AppContext'
import { Empty, Modal, Table } from '../ui'

const isAdmin = (user) => user && ['college_admin', 'super_admin'].includes(user.role)

export function downloadText(filename, text) {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv;charset=utf-8' }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

const KINDS = [
  ['notes', 'Notes'],
  ['question_bank', 'Question bank'],
  ['question_paper', 'Question paper'],
  ['textbook', 'Textbook'],
  ['lab', 'Lab file'],
  ['syllabus', 'Syllabus'],
  ['resource_folder', 'Folder'],
  ['youtube_search', 'YouTube link / search'],
]

/* Question banks, papers, textbooks, YouTube search links... for a subject or one module */
export function ResourcePanel({ subjectId, moduleId = null, items, onChanged }) {
  const { toast } = useApp()
  const blank = { kind: moduleId ? 'youtube_search' : 'question_bank', title: '', url: '' }
  const [form, setForm] = useState(blank)
  const [editId, setEditId] = useState(null)

  const save = async (e) => {
    e.preventDefault()
    try {
      await api(editId ? `/api/admin/resources/${editId}` : '/api/admin/resources', {
        method: editId ? 'PUT' : 'POST',
        body: { subject_id: subjectId, module_id: moduleId, ...form },
      })
      toast(editId ? 'Link updated' : 'Link added')
      setForm(blank)
      setEditId(null)
      onChanged()
    } catch (err) {
      toast(err.message)
    }
  }
  const remove = async (r) => {
    if (!window.confirm(`Remove "${r.title}"?`)) return
    await api(`/api/admin/resources/${r.id}`, { method: 'DELETE' })
    onChanged()
  }

  return (
    <div className="grid gap-2">
      {items.map((r) => (
        <div key={r.id} className="flex justify-between items-center gap-2 text-xs">
          <a className="underline truncate" href={r.open_url} target="_blank" rel="noreferrer">
            <span className="chip">{(KINDS.find((k) => k[0] === r.kind) || [0, r.kind])[1]}</span> {r.title}
            {r.link_healthy ? '' : ' (link broken)'}
          </a>
          <span className="flex gap-1 shrink-0">
            <button type="button" className="btn s g" onClick={() => { setEditId(r.id); setForm({ kind: r.kind, title: r.title, url: r.url }) }}>Edit</button>
            <button type="button" className="btn s r" onClick={() => remove(r)}>Remove</button>
          </span>
        </div>
      ))}
      <form className="grid gap-2 md:grid-cols-[140px_1fr_1.4fr_auto]" onSubmit={save}>
        <select value={form.kind} onChange={(e) => setForm({ ...form, kind: e.target.value })}>
          {KINDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <input type="text" required placeholder="Title" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        <input type="text" required placeholder="Drive or YouTube link" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
        <span className="flex gap-1">
          <button className="btn s">{editId ? 'Update' : 'Add'}</button>
          {editId && <button type="button" className="btn s g" onClick={() => { setEditId(null); setForm(blank) }}>Cancel</button>}
        </span>
      </form>
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Module editor: name, description, notes and YouTube links in one place */
/* ------------------------------------------------------------------ */

const blankModule = (n = 1) => ({
  id: null,
  module_number: n,
  title: '',
  description: '',
  topicsText: '',
  estimated_hours: 4,
  status: 'Published',
  notes: [],
  videos: [],
})

export function ModuleEditor({ subject, onChanged }) {
  const { toast } = useApp()
  const [mods, setMods] = useState([])
  const [form, setForm] = useState(null)
  const [saving, setSaving] = useState(false)

  const [subjRes, setSubjRes] = useState([])
  const [extraLinks, setExtraLinks] = useState({ videos: [], notes: [], papers: [] })
  const [loadingMods, setLoadingMods] = useState(true)

  const load = async () => {
    setLoadingMods(true)
    try {
      const [mList, rList, extra] = await Promise.all([
        api(`/api/admin/subjects/${subject.id}/modules`),
        api(`/api/admin/subjects/${subject.id}/resources`),
        api(`/api/admin/subjects/${subject.id}/extra-links`).catch(() => ({ videos: [], notes: [], papers: [] })),
      ])
      setMods(Array.isArray(mList) ? mList : [])
      setSubjRes(Array.isArray(rList) ? rList.filter((r) => !r.module_id) : [])
      setExtraLinks(extra || { videos: [], notes: [], papers: [] })
    } catch (err) {
      toast(err.message || 'Could not load modules and links')
    } finally {
      setLoadingMods(false)
    }
  }
  useEffect(() => {
    load()
  }, [subject.id])

  const edit = (m) =>
    setForm({
      ...m,
      topicsText: (m.topics || []).join(', '),
      notes: m.notes.map((n) => ({ id: n.id, title: n.title, drive_url: n.drive_file_id })),
      videos: m.videos.map((v) => ({ id: v.id, title: v.title, url: v.url })),
    })

  const nextNumber = () => Math.min(10, Math.max(0, ...mods.map((m) => m.module_number)) + 1)

  const save = async (e) => {
    e.preventDefault()
    setSaving(true)
    const body = {
      subject_id: subject.id,
      module_number: Number(form.module_number),
      title: form.title,
      description: form.description,
      topics: form.topicsText.split(',').map((t) => t.trim()).filter(Boolean),
      estimated_hours: Number(form.estimated_hours),
      status: form.status,
      notes: form.notes.filter((n) => n.drive_url.trim()),
      videos: form.videos.filter((v) => v.url.trim()),
    }
    try {
      await api(form.id ? `/api/admin/modules/${form.id}` : '/api/admin/modules', {
        method: form.id ? 'PUT' : 'POST',
        body,
      })
      toast(form.id ? 'Module updated' : 'Module added')
      setForm(null)
      await load()
      onChanged?.()
    } catch (err) {
      toast(err.message)
    } finally {
      setSaving(false)
    }
  }

  const remove = async (m) => {
    if (!window.confirm(`Delete Module ${m.module_number}: ${m.title}? Its notes and videos go with it.`)) return
    try {
      await api(`/api/admin/modules/${m.id}`, { method: 'DELETE' })
    } catch (err) {
      if (err.status === 409 && window.confirm(`${err.message}\n\nDelete anyway?`)) {
        await api(`/api/admin/modules/${m.id}?force=true`, { method: 'DELETE' })
      } else {
        toast(err.message)
        return
      }
    }
    toast('Module deleted')
    await load()
    onChanged?.()
  }

  const setRow = (key, i, patch) =>
    setForm({ ...form, [key]: form[key].map((r, j) => (j === i ? { ...r, ...patch } : r)) })
  const delRow = (key, i) => setForm({ ...form, [key]: form[key].filter((_, j) => j !== i) })

  if (form) {
    return (
      <form className="grid gap-3" onSubmit={save}>
        <b>{form.id ? `Edit Module ${form.module_number}` : 'Add module'}</b>
        <div className="grid grid-cols-[90px_1fr] gap-2">
          <input type="number" min={1} max={10} required value={form.module_number} onChange={(e) => setForm({ ...form, module_number: e.target.value })} />
          <input type="text" required placeholder="Module name" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </div>
        <textarea rows={3} placeholder="Module description" value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <input type="text" placeholder="Topics (comma separated)" value={form.topicsText} onChange={(e) => setForm({ ...form, topicsText: e.target.value })} />
        <div className="grid grid-cols-2 gap-2">
          <label className="text-xs mut">
            Estimated hours
            <input type="number" min={0} step="0.5" value={form.estimated_hours} onChange={(e) => setForm({ ...form, estimated_hours: e.target.value })} />
          </label>
          <label className="text-xs mut">
            Visibility
            <select value={form.status} onChange={(e) => setForm({ ...form, status: e.target.value })}>
              <option value="Published">Published</option>
              <option value="Draft">Draft</option>
              <option value="Hidden">Hidden</option>
            </select>
          </label>
        </div>

        <div className="p-3 border border-[var(--bd)] rounded-lg grid gap-2">
          <b className="text-sm">Notes (Google Drive, sharing: Anyone with the link)</b>
          {form.notes.map((n, i) => (
            <div key={i} className="grid grid-cols-[1fr_1.5fr_auto] gap-2">
              <input type="text" placeholder="Note title" value={n.title} onChange={(e) => setRow('notes', i, { title: e.target.value })} />
              <input type="text" required placeholder="Drive link or file ID" value={n.drive_url} onChange={(e) => setRow('notes', i, { drive_url: e.target.value })} />
              <button type="button" className="btn s r" onClick={() => delRow('notes', i)}>Remove</button>
            </div>
          ))}
          <button type="button" className="btn s g" onClick={() => setForm({ ...form, notes: [...form.notes, { title: '', drive_url: '' }] })}>+ Add note link</button>
        </div>

        <div className="p-3 border border-[var(--bd)] rounded-lg grid gap-2">
          <b className="text-sm">YouTube videos</b>
          {form.videos.map((v, i) => (
            <div key={i} className="grid grid-cols-[1fr_1.5fr_auto] gap-2">
              <input type="text" placeholder="Video title" value={v.title} onChange={(e) => setRow('videos', i, { title: e.target.value })} />
              <input type="text" required placeholder="YouTube link" value={v.url} onChange={(e) => setRow('videos', i, { url: e.target.value })} />
              <button type="button" className="btn s r" onClick={() => delRow('videos', i)}>Remove</button>
            </div>
          ))}
          <button type="button" className="btn s g" onClick={() => setForm({ ...form, videos: [...form.videos, { title: '', url: '' }] })}>+ Add YouTube link</button>
        </div>

        <div className="flex gap-2">
          <button className="btn" disabled={saving}>{saving ? 'Saving...' : 'Save module'}</button>
          <button type="button" className="btn g" onClick={() => setForm(null)}>Cancel</button>
        </div>
      </form>
    )
  }

  return (
    <div className="grid gap-3">
      <div className="flex justify-between items-center">
        <small className="mut">Each module holds its own name, description, notes and videos.</small>
        <button type="button" className="btn s" onClick={() => setForm(blankModule(nextNumber()))}>+ Add module</button>
      </div>
      <div className="p-3 border border-[var(--bd)] rounded-lg grid gap-2">
        <b className="text-sm">Subject resources (question banks, papers, textbooks, lab files, YouTube playlists)</b>
        <ResourcePanel subjectId={subject.id} items={subjRes} onChanged={load} />
      </div>
      {(extraLinks.videos?.length > 0 || extraLinks.notes?.length > 0 || extraLinks.papers?.length > 0) && (
        <div className="p-3 border border-[var(--bd)] rounded-lg grid gap-1.5">
          <b className="text-sm">Existing Subject-level Videos, Unlinked Notes &amp; Question Papers</b>
          {extraLinks.videos?.map((v) => (
            <a key={`ev-${v.id}`} className="text-xs underline" href={v.url || v.embed_url} target="_blank" rel="noreferrer">
              <span className="chip">YouTube</span> {v.title}{v.link_healthy === false ? ' (link broken)' : ''}
            </a>
          ))}
          {extraLinks.notes?.map((n) => (
            <a key={`en-${n.id}`} className="text-xs underline" href={n.preview_url} target="_blank" rel="noreferrer">
              <span className="chip">Notes</span> {n.title}{n.link_healthy === false ? ' (link broken)' : ''}
            </a>
          ))}
          {extraLinks.papers?.map((p) => (
            <a key={`ep-${p.id}`} className="text-xs underline" href={p.preview_url} target="_blank" rel="noreferrer">
              <span className="chip">Paper</span> {p.title} ({p.exam_month} {p.exam_year}) · {p.status}
            </a>
          ))}
        </div>
      )}
      {loadingMods && <p className="mut text-sm">Loading modules and links...</p>}
      {!loadingMods && mods.length === 0 && <p className="mut text-sm">No modules yet.</p>}
      {mods.map((m) => (
        <div key={m.id} className="p-3 border border-[var(--bd)] rounded-lg grid gap-1">
          <div className="flex justify-between items-start gap-2">
            <div>
              <b>Module {m.module_number}: {m.title}</b>
              <span className={`chip ml-2 ${m.status === 'Published' ? 'ok' : 'warn'}`}>{m.status}</span>
            </div>
            <div className="flex gap-2">
              <button type="button" className="btn s g" onClick={() => edit(m)}>Edit</button>
              <button type="button" className="btn s r" onClick={() => remove(m)}>Delete</button>
            </div>
          </div>
          {m.description && <p className="text-sm mut">{m.description}</p>}
          <div className="text-xs mut">
            {m.notes.length} note(s) · {m.videos.length} video(s) · {m.estimated_hours}h
          </div>
          <div className="grid gap-1 mt-1">
            {m.notes.map((n) => (
              <a key={n.id} className="text-xs underline" href={n.preview_url} target="_blank" rel="noreferrer">
                <span className="chip">Notes</span> {n.title}{n.link_healthy ? '' : ' (link broken)'}
              </a>
            ))}
            {m.videos.map((v) => (
              <a key={v.id} className="text-xs underline" href={v.url} target="_blank" rel="noreferrer">
                <span className="chip">Video</span> {v.title}
              </a>
            ))}
          </div>
          <div className="mt-2">
            <small className="mut">YouTube links, question banks and other links for this module (what students see):</small>
            <ResourcePanel subjectId={subject.id} moduleId={m.id} items={m.resources} onChanged={load} />
          </div>
        </div>
      ))}
    </div>
  )
}

/* ------------------------------------------------------------------ */
/* Students, branches and semesters                                    */
/* ------------------------------------------------------------------ */

const blankStudent = { batch_year: new Date().getFullYear(), semester: 1, branch: '', usn: '', name: '', phone: '', email: '', scheme_id: '' }

export function AdminStudentsPage() {
  const { user, toast } = useApp()
  const [rows, setRows] = useState([])
  const [total, setTotal] = useState(0)
  const [branches, setBranches] = useState([])
  const [sems, setSems] = useState([])
  const [sem, setSem] = useState('')
  const [branch, setBranch] = useState('')
  const [q, setQ] = useState('')
  const [form, setForm] = useState(null) // student being added/edited
  const [brForm, setBrForm] = useState(null)
  const [move, setMove] = useState({ from: 1, to: 2 })
  const [schemes, setSchemes] = useState([])
  const [batches, setBatches] = useState([])
  const [schemeFilter, setSchemeFilter] = useState('')

  const loadMeta = async () => {
    setBranches(await api('/api/admin/branches'))
    setSems(await api('/api/admin/semesters'))
    setSchemes(await api('/api/admin/schemes'))
    setBatches(await api('/api/admin/batches'))
  }
  const loadRows = async () => {
    const p = new URLSearchParams()
    if (sem) p.set('semester', sem)
    if (branch) p.set('branch', branch)
    if (schemeFilter) p.set('scheme_id', schemeFilter)
    if (q.trim()) p.set('q', q.trim())
    const res = await api(`/api/admin/students?${p}`)
    setRows(res.students)
    setTotal(res.total)
  }
  const reload = () => Promise.all([loadMeta(), loadRows()])

  useEffect(() => {
    if (isAdmin(user)) loadMeta()
  }, [user])
  useEffect(() => {
    if (!isAdmin(user)) return
    const t = setTimeout(loadRows, 250)
    return () => clearTimeout(t)
  }, [user, sem, branch, schemeFilter, q])

  if (!isAdmin(user)) return <Empty t="Admin access required" d="Sign in with an admin account." />

  const run = async (fn, okMsg) => {
    try {
      await fn()
      if (okMsg) toast(okMsg)
      await reload()
    } catch (err) {
      toast(err.message)
    }
  }

  const saveStudent = (e) => {
    e.preventDefault()
    const body = { ...form, semester: Number(form.semester), batch_year: Number(form.batch_year), scheme_id: form.scheme_id ? Number(form.scheme_id) : null }
    run(async () => {
      await api(form.id ? `/api/admin/students/${form.id}` : '/api/admin/students', { method: form.id ? 'PUT' : 'POST', body })
      setForm(null)
    }, form.id ? 'Student updated' : 'Student added')
  }

  const removeStudent = (r) => {
    const msg = r.registered
      ? `${r.name} already has an account. Remove from the college list too?\n\nOK = remove from list and disable their login.\nCancel = keep.`
      : `Remove ${r.name} (${r.usn}) from the college list?`
    if (!window.confirm(msg)) return
    run(() => api(`/api/admin/students/${r.id}?delete_account=${r.registered}`, { method: 'DELETE' }), 'Student removed')
  }

  const removeSemester = async (s) => {
    const c = await api(`/api/admin/students?semester=${s}&limit=1`)
    if (!c.total) return toast(`Semester ${s} has no students.`)
    if (!window.confirm(`Remove all ${c.total} student(s) of semester ${s} from the college list? This cannot be undone.`)) return
    run(() => api(`/api/admin/students?semester=${s}&confirm=true`, { method: 'DELETE' }), `Semester ${s} students removed`)
  }

  const saveBranch = (e) => {
    e.preventDefault()
    run(async () => {
      if (brForm.id) await api(`/api/admin/branches/${brForm.id}`, { method: 'PUT', body: { code: brForm.code, name: brForm.name } })
      else await api('/api/admin/branches', { method: 'POST', body: { code: brForm.code, name: brForm.name } })
      setBrForm(null)
    }, brForm.id ? 'Branch updated' : 'Branch added')
  }

  const removeBranch = async (b) => {
    if (!window.confirm(`Remove branch ${b.code}?`)) return
    try {
      await api(`/api/admin/branches/${b.id}`, { method: 'DELETE' })
    } catch (err) {
      if (err.status === 409 && window.confirm(`${err.message}\n\nRemove anyway?`)) {
        await api(`/api/admin/branches/${b.id}?force=true`, { method: 'DELETE' })
      } else return toast(err.message)
    }
    toast('Branch removed')
    reload()
  }

  const schemeName = (id) => schemes.find((x) => x.id === id)?.name || '-'

  // Grant a whole batch the next semester (every student in it goes up by one).
  const promoteBatch = (b) => {
    if (b.semester >= 8) return toast('This batch is already in semester 8.')
    if (!window.confirm(`Move ${b.students} student(s) of batch ${b.batch_year} (${b.scheme_name || 'no scheme'}) from semester ${b.semester} to semester ${b.semester + 1}?`)) return
    run(async () => {
      const p = new URLSearchParams({ batch_year: b.batch_year })
      if (b.scheme_id) p.set('scheme_id', b.scheme_id)
      const r = await api(`/api/admin/students/promote?${p}`, { method: 'POST' })
      toast(`${r.promoted} student(s) moved up a semester`)
    })
  }

  const setBatchScheme = (b, schemeId) => {
    if (!schemeId || Number(schemeId) === b.scheme_id) return
    if (!window.confirm(`Put all ${b.students} student(s) of batch ${b.batch_year}, semester ${b.semester} on ${schemeName(Number(schemeId))}?`)) return
    run(async () => {
      const r = await api(`/api/admin/students/set-scheme?scheme_id=${schemeId}&batch_year=${b.batch_year}&semester=${b.semester}`, { method: 'POST' })
      toast(`${r.updated} student(s) updated`)
    })
  }

  const doMove = () => {
    if (!window.confirm(`Move all semester ${move.from} students to semester ${move.to}?`)) return
    run(async () => {
      const r = await api(`/api/admin/students/bulk-move?from_semester=${move.from}&to_semester=${move.to}`, { method: 'POST' })
      toast(`Moved ${r.moved} student(s)`)
    })
  }

  const exportCsv = async () => {
    const r = await api('/api/admin/export/students')
    downloadText(r.filename, r.csv)
  }

  const importCsv = async (e) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    const fd = new FormData()
    fd.append('file', f)
    try {
      const r = await api('/api/admin/students/import', { method: 'POST', body: fd })
      toast(`Added ${r.added}, updated ${r.updated}${r.errors.length ? `, ${r.errors.length} row(s) skipped: ${r.errors[0]}` : ''}`)
      reload()
    } catch (err) {
      toast(err.message)
    }
  }

  const F = (k) => ({ value: form[k], onChange: (e) => setForm({ ...form, [k]: e.target.value }) })

  return (
    <div className="grid gap-6">
      <div className="card flex flex-wrap justify-between items-center gap-3">
        <div>
          <h3 className="mb-0">Students</h3>
          <small className="mut">Students cannot edit their own details. Add, edit or remove a student's scheme, semester, branch, USN, name, phone and email here. {total} match.</small>
        </div>
        <div className="flex flex-wrap gap-2 items-center">
          <label className="btn g s cursor-pointer">
            Import CSV
            <input type="file" accept=".csv" className="hidden" onChange={importCsv} />
          </label>
          <button type="button" className="btn g s" onClick={exportCsv}>Export CSV</button>
          <button type="button" className="btn s" onClick={() => setForm({ ...blankStudent, branch: branches[0]?.code || '', scheme_id: schemes.find((x) => x.kind === 'VTU')?.id || '' })}>+ Add student</button>
        </div>
      </div>

      <div className="card grid gap-3">
        <div className="flex justify-between items-center flex-wrap gap-2">
          <h3 className="mb-0">Batches</h3>
          <small className="mut">When a new semester starts, move the batch up. Set each batch's scheme (VTU 2022 or Autonomous 2025).</small>
        </div>
        {batches.length === 0 && <small className="mut">No students yet.</small>}
        {batches.map((b) => (
          <div key={`${b.batch_year}-${b.scheme_id}-${b.semester}`} className="flex flex-wrap justify-between items-center gap-2 text-sm">
            <span><b>Batch {b.batch_year}</b> · Semester {b.semester} <span className="mut">({b.students} students)</span></span>
            <span className="flex flex-wrap gap-2 items-center">
              <select value={b.scheme_id || ''} onChange={(e) => setBatchScheme(b, e.target.value)} title="Scheme">
                {schemes.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
              </select>
              <button type="button" className="btn s" disabled={b.semester >= 8} onClick={() => promoteBatch(b)}>
                {b.semester >= 8 ? 'Final semester' : `Move to semester ${b.semester + 1}`}
              </button>
            </span>
          </div>
        ))}
      </div>

      <div className="card grid gap-2 md:grid-cols-4">
        <select value={schemeFilter} onChange={(e) => setSchemeFilter(e.target.value)}>
          <option value="">All schemes</option>
          {schemes.map((x) => <option key={x.id} value={x.id}>{x.name} ({x.students})</option>)}
        </select>
        <select value={sem} onChange={(e) => setSem(e.target.value)}>
          <option value="">All semesters</option>
          {sems.map((s) => <option key={s.semester} value={s.semester}>Semester {s.semester} ({s.students})</option>)}
        </select>
        <select value={branch} onChange={(e) => setBranch(e.target.value)}>
          <option value="">All branches</option>
          {branches.map((b) => <option key={b.id} value={b.code}>{b.code} ({b.students})</option>)}
        </select>
        <input type="text" placeholder="Search USN, name, email, phone" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>

      <Table
        rows={rows}
        cols={[
          ['USN', (r) => r.usn],
          ['Name', (r) => r.name],
          ['Scheme', (r) => schemeName(r.scheme_id)],
          ['Sem', (r) => r.semester],
          ['Branch', (r) => r.branch],
          ['Phone', (r) => r.phone],
          ['Email', (r) => r.email],
          ['Account', (r) => <span className={`chip ${r.registered ? 'ok' : ''}`}>{r.registered ? 'Registered' : 'Not yet'}</span>],
        ]}
        act={(r) => (
          <>
            <button type="button" className="btn s g" onClick={() => setForm({ ...r })}>Edit</button>
            <button type="button" className="btn s r" onClick={() => removeStudent(r)}>Remove</button>
          </>
        )}
      />

      <div className="grid gap-6 md:grid-cols-2">
        <div className="card grid gap-2">
          <div className="flex justify-between items-center">
            <h3 className="mb-0">Branches</h3>
            <button type="button" className="btn s" onClick={() => setBrForm({ code: '', name: '' })}>+ Add branch</button>
          </div>
          {branches.map((b) => (
            <div key={b.id} className="flex justify-between items-center gap-2 text-sm">
              <span><b>{b.code}</b> · {b.name} <span className="mut">({b.students} students, {b.subjects} subjects)</span></span>
              <span className="flex gap-2">
                <button type="button" className="btn s g" onClick={() => setBrForm({ id: b.id, code: b.code, name: b.name })}>Edit</button>
                <button type="button" className="btn s r" onClick={() => removeBranch(b)}>Remove</button>
              </span>
            </div>
          ))}
        </div>

        <div className="card grid gap-2">
          <h3 className="mb-0">Semesters</h3>
          {sems.map((s) => (
            <div key={s.semester} className="flex justify-between items-center gap-2 text-sm">
              <span><b>Semester {s.semester}</b> <span className="mut">({s.students} students, {s.subjects} subjects)</span></span>
              <button type="button" className="btn s r" disabled={!s.students} onClick={() => removeSemester(s.semester)}>Remove students</button>
            </div>
          ))}
          <div className="grid grid-cols-[1fr_1fr_auto] gap-2 mt-2 items-end">
            <label className="text-xs mut">From sem<input type="number" min={1} max={8} value={move.from} onChange={(e) => setMove({ ...move, from: Number(e.target.value) })} /></label>
            <label className="text-xs mut">To sem<input type="number" min={1} max={8} value={move.to} onChange={(e) => setMove({ ...move, to: Number(e.target.value) })} /></label>
            <button type="button" className="btn s" onClick={doMove}>Move all</button>
          </div>
        </div>
      </div>

      <Modal open={!!form} onClose={() => setForm(null)} title={form?.id ? 'Edit student' : 'Add student'}>
        {form && (
          <form className="grid gap-2" onSubmit={saveStudent}>
            <input type="text" required placeholder="Full name" {...F('name')} />
            <input type="text" required placeholder="USN" {...F('usn')} />
            <div className="grid grid-cols-3 gap-2">
              <input type="number" min={1} max={8} required title="Semester" {...F('semester')} />
              <input type="text" required list="branch-codes" placeholder="Branch" {...F('branch')} />
              <input type="number" required title="Batch year" {...F('batch_year')} />
            </div>
            <select required value={form.scheme_id || ''} onChange={(e) => setForm({ ...form, scheme_id: e.target.value })} title="Scheme">
              <option value="">Scheme</option>
              {schemes.map((x) => <option key={x.id} value={x.id}>{x.name}</option>)}
            </select>
            <datalist id="branch-codes">{branches.map((b) => <option key={b.id} value={b.code} />)}</datalist>
            <input type="tel" required placeholder="Phone" {...F('phone')} />
            <input type="email" required placeholder="Email" {...F('email')} />
            {form.registered && <small className="mut">This student has an account; changes also update their login details.</small>}
            <button className="btn">Save</button>
          </form>
        )}
      </Modal>

      <Modal open={!!brForm} onClose={() => setBrForm(null)} title={brForm?.id ? 'Edit branch' : 'Add branch'}>
        {brForm && (
          <form className="grid gap-2" onSubmit={saveBranch}>
            <input type="text" required placeholder="Code (e.g. CSE)" value={brForm.code} onChange={(e) => setBrForm({ ...brForm, code: e.target.value })} />
            <input type="text" required placeholder="Name" value={brForm.name} onChange={(e) => setBrForm({ ...brForm, name: e.target.value })} />
            {brForm.id && <small className="mut">Renaming the code also updates the students in that branch.</small>}
            <button className="btn">Save</button>
          </form>
        )}
      </Modal>
    </div>
  )
}
