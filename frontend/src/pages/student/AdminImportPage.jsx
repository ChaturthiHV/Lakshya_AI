import { useState } from 'react'
import { commitImport, dryRunImport, getDatasets } from '../../api/student/admin'
import Alert from '../../components/ui/Alert'
import Button from '../../components/ui/Button'
import Card from '../../components/ui/Card'
import Field from '../../components/ui/Field'
import Spinner from '../../components/ui/Spinner'
import Table from '../../components/ui/Table'
import useAsync from '../../hooks/useAsync'

export default function AdminImportPage() {
  const datasets = useAsync(getDatasets, [])
  const [dataset, setDataset] = useState('')
  const [file, setFile] = useState(null)
  const [report, setReport] = useState(null)
  const [done, setDone] = useState(null)
  const [busy, setBusy] = useState(false)
  const [err, setErr] = useState(null)
  const current = datasets.data?.find((d) => d.name === dataset)

  const reset = () => {
    setReport(null)
    setDone(null)
    setErr(null)
  }

  async function run(fn, setter) {
    setBusy(true)
    setErr(null)
    try {
      setter(await fn(dataset, file))
    } catch (e) {
      setErr(e.message)
    } finally {
      setBusy(false)
    }
  }

  if (datasets.loading) return <Spinner />
  if (datasets.error) return <Alert tone="error">{datasets.error.message}</Alert>

  return (
    <div className="space-y-5">
      <h1 className="text-2xl font-bold text-navy">Import curated data</h1>
      <Alert tone="info">
        Every row needs <b>source_url</b>, <b>source_name</b> and <b>date_checked</b>. Rows without them are
        rejected. Run a dry run first.
      </Alert>
      <Card>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            as="select"
            id="dataset"
            label="Dataset"
            value={dataset}
            onChange={(e) => {
              setDataset(e.target.value)
              reset()
            }}
          >
            <option value="">Select dataset</option>
            {datasets.data?.map((d) => (
              <option key={d.name} value={d.name}>
                {d.name}
              </option>
            ))}
          </Field>
          <Field
            id="file"
            type="file"
            accept=".csv,text/csv"
            label="CSV file"
            onChange={(e) => {
              setFile(e.target.files?.[0] || null)
              reset()
            }}
          />
        </div>
        {current?.required_columns && (
          <p className="mt-3 text-[12px] text-ink/60">Columns: {current.required_columns.join(', ')}</p>
        )}
        <div className="mt-4 flex gap-3">
          <Button
            variant="outline"
            disabled={!dataset || !file || busy}
            onClick={() => run(dryRunImport, setReport)}
          >
            Dry run
          </Button>
          <Button disabled={!report || !report.rows_valid || busy} onClick={() => run(commitImport, setDone)}>
            Import valid rows
          </Button>
        </div>
      </Card>

      {err && <Alert tone="error">{err}</Alert>}
      {done && (
        <Alert tone="success">
          Imported {done.rows_written ?? done.rows_valid} rows into {dataset}.
        </Alert>
      )}
      {report && !done && (
        <Card title="Dry-run report">
          <p className="text-[13px] text-ink/80">
            {report.rows_total} rows · <b className="text-brand-600">{report.rows_valid} valid</b> ·{' '}
            <b className="text-red-600">{report.rows_rejected} rejected</b>
          </p>
          {report.errors?.length > 0 && (
            <div className="mt-3">
              <Table
                columns={[
                  { key: 'row', label: 'Row' },
                  { key: 'field', label: 'Field' },
                  { key: 'message', label: 'Problem' },
                ]}
                rows={report.errors}
              />
            </div>
          )}
        </Card>
      )}
    </div>
  )
}
