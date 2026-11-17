import { useState } from 'react'
import { getSubjects } from '../../api/academics/subjects'
import { getResources, getVtuLinks } from '../../api/learning/resources'
import ResourceLink from '../../components/learning/ResourceLink'
import Alert from '../../components/ui/Alert'
import EmptyState from '../../components/ui/EmptyState'
import Field from '../../components/ui/Field'
import Spinner from '../../components/ui/Spinner'
import useAsync from '../../hooks/useAsync'

export default function ResourcesPage() {
  const subjects = useAsync(getSubjects, [])
  const vtu = useAsync(getVtuLinks, [])
  const [code, setCode] = useState('')
  const [match, setMatch] = useState(true)
  const links = useAsync(
    () => getResources({ subject_code: code, level_match: match ? 'true' : '' }),
    [code, match],
  )

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Study resources</h1>
      <div className="flex flex-wrap items-end gap-4">
        <Field
          as="select"
          id="subject"
          label="Subject"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          className="min-w-[260px]"
        >
          <option value="">All subjects</option>
          {subjects.data?.map((s) => (
            <option key={s.code} value={s.code}>
              {s.code} · {s.name}
            </option>
          ))}
        </Field>
        <label className="flex items-center gap-2 pb-2 text-[13px] text-ink/80">
          <input
            type="checkbox"
            checked={match}
            onChange={(e) => setMatch(e.target.checked)}
            className="accent-[#0E9F6E]"
          />
          Match my competency level
        </label>
      </div>
      {links.loading ? (
        <Spinner />
      ) : links.error ? (
        <Alert tone="error">{links.error.message}</Alert>
      ) : !links.data?.length ? (
        <EmptyState icon="book" title="No links yet">
          Links are loaded from curated, source-checked CSV files. None match this filter yet.
        </EmptyState>
      ) : (
        <ul className="space-y-2">
          {links.data.map((l) => (
            <ResourceLink key={l.link_id} link={l} />
          ))}
        </ul>
      )}
      <section>
        <h2 className="mb-2 text-[15px] font-semibold text-navy">Official VTU pages</h2>
        {vtu.loading ? (
          <Spinner />
        ) : vtu.error ? (
          <Alert tone="error">{vtu.error.message}</Alert>
        ) : !vtu.data?.length ? (
          <p className="text-[13px] text-ink/60">No official VTU links have been imported yet.</p>
        ) : (
          <ul className="space-y-2">
            {vtu.data.map((l) => (
              <ResourceLink key={l.url} link={{ ...l, official: true, link_type: l.resource_type }} />
            ))}
          </ul>
        )}
      </section>
    </div>
  )
}
