export default function QuizQuestion({ q, index, value, onChange }) {
  const options = Object.entries(q.options || {})
  return (
    <fieldset className="rounded-xl border border-slate-100 bg-white p-4">
      <legend className="px-1 text-[11px] font-semibold uppercase tracking-wide text-brand">
        Q{index + 1}
        {q.skill_name ? ` · ${q.skill_name}` : ''}
      </legend>
      <p className="text-[14px] font-medium text-ink">{q.question}</p>
      <div className="mt-3 space-y-2">
        {options.map(([key, text]) => (
          <label
            key={key}
            className={`flex cursor-pointer items-start gap-3 rounded-lg border px-3 py-2 text-[13px] transition ${
              value === key ? 'border-brand bg-brand-50' : 'border-slate-200 hover:bg-mist'
            }`}
          >
            <input
              type="radio"
              name={q.question_id}
              value={key}
              checked={value === key}
              onChange={() => onChange(key)}
              className="mt-1 accent-[#0E9F6E]"
            />
            <span>
              <b className="uppercase">{key}.</b> {text}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
