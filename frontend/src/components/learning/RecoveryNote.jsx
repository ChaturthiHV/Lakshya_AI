import Icon from '../ui/Icons'

// Missed-task recovery message (feature 55). `source` is 'gemini' or 'template'.
export default function RecoveryNote({ note }) {
  if (!note?.message) return null
  return (
    <aside className="flex gap-3 rounded-2xl border border-brand-100 bg-brand-50 p-4 text-[13px] text-ink/85">
      <Icon name="bulb" className="mt-0.5 h-5 w-5 shrink-0 text-brand" />
      <div>
        <p>{note.message}</p>
        {note.source && (
          <p className="mt-1 text-[10.5px] text-ink/45">
            {note.source === 'gemini' ? 'Written by Gemini' : 'Standard message'}
          </p>
        )}
      </div>
    </aside>
  )
}
