import EmptyState from './EmptyState'

// columns: [{ key, label, render?(row) }]
export default function Table({ columns, rows, empty = 'Nothing to show yet.', rowKey = 'id' }) {
  if (!rows?.length) return <EmptyState title={empty} />
  return (
    <div className="overflow-x-auto rounded-xl border border-slate-100">
      <table className="min-w-full text-left text-[13px]">
        <thead className="bg-brand-50 text-[11.5px] uppercase tracking-wide text-navy">
          <tr>
            {columns.map((c) => (
              <th key={c.key} className="px-4 py-2.5 font-semibold">
                {c.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-slate-100 bg-white">
          {rows.map((r, i) => (
            <tr key={r[rowKey] ?? i}>
              {columns.map((c) => (
                <td key={c.key} className="px-4 py-2.5 align-top text-ink/85">
                  {c.render ? c.render(r) : r[c.key]}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
