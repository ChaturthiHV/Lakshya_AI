import { useState } from 'react'
import { getSkillCatalog } from '../../api/academics/skillGap'
import { analyzeJD, getRoleGap, saveJD } from '../../api/student/jd'
import JDResultTable from '../../components/student/JDResultTable'
import Alert from '../../components/ui/Alert'
import Badge from '../../components/ui/Badge'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import useAsync from '../../hooks/useAsync'

function GapList({ title, tone, items }) {
  return (
    <Card title={title}>
      {items?.length ? (
        <div className="flex flex-wrap gap-2">
          {items.map((s) => (
            <Badge key={s.skill_id} tone={tone}>
              {s.name}
            </Badge>
          ))}
        </div>
      ) : (
        <p className="text-[13px] text-ink/55">None.</p>
      )}
    </Card>
  )
}

export default function JDAnalysisPage() {
  const catalog = useAsync(getSkillCatalog, [])
  const [jd, setJd] = useState('')
  const [role, setRole] = useState('')
  const [analysis, setAnalysis] = useState(null)
  const [rows, setRows] = useState([])
  const [gap, setGap] = useState(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState(null)

  async function analyse(e) {
    e.preventDefault()
    setBusy(true)
    setNotice(null)
    setGap(null)
    try {
      const res = await analyzeJD({ jd_text: jd, role_title: role || null })
      setAnalysis(res)
      setRows(res.skills || [])
    } catch (err) {
      // Student opted out of Gemini: let them pick the skills by hand instead.
      if (err.code === 'gemini_opted_out') {
        setAnalysis({ analysis_id: null })
        setRows([])
        setNotice({
          tone: 'info',
          text: 'Gemini is switched off in your profile, so skills were not extracted automatically. Add them from the list below.',
        })
      } else {
        setNotice({ tone: 'error', text: err.message })
      }
    } finally {
      setBusy(false)
    }
  }

  async function save() {
    setBusy(true)
    setNotice(null)
    try {
      const saved = await saveJD({
        analysis_id: analysis?.analysis_id,
        role_title: role || null,
        skills: rows.map((r) => ({ skill_id: r.skill_id, importance: r.importance })),
      })
      setGap(await getRoleGap(saved.analysis_id))
    } catch (err) {
      setNotice({ tone: 'error', text: err.message })
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Job description analysis</h1>
      <Alert tone="warning">
        Paste only the public job description. Do not include personal data such as names, phone numbers or
        emails.
      </Alert>
      <Card>
        <form onSubmit={analyse} className="space-y-3">
          <Field
            id="role"
            label="Role title (optional)"
            value={role}
            onChange={(e) => setRole(e.target.value)}
          />
          <Field
            as="textarea"
            id="jd"
            rows={9}
            label="Job description"
            required
            value={jd}
            onChange={(e) => setJd(e.target.value)}
          />
          <Button type="submit" disabled={busy || jd.trim().length < 30}>
            {busy ? 'Working…' : 'Analyse'}
          </Button>
        </form>
      </Card>
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}

      {analysis && (
        <Card
          title="Review the skills found"
          action={
            <Button size="sm" disabled={busy || !rows.length} onClick={save}>
              Save and see my gap
            </Button>
          }
        >
          <p className="mb-3 text-[12.5px] text-ink/65">
            Check each skill, change its importance or remove it. Nothing is saved until you press save.
          </p>
          <JDResultTable rows={rows} catalog={catalog.data || []} onChange={setRows} />
        </Card>
      )}

      {gap && (
        <div className="grid gap-4 md:grid-cols-3">
          <GapList title="Must have" tone="red" items={gap.must_have} />
          <GapList title="Good to have" tone="amber" items={gap.good_to_have} />
          <GapList title="Already covered" tone="green" items={gap.covered} />
        </div>
      )}
    </div>
  )
}
