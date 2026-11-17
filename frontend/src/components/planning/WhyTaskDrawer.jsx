import { getWhy } from '../../api/planning/roadmap'
import useAsync from '../../hooks/useAsync'
import Alert from '../ui/Alert'
import Button from '../ui/Button'
import Spinner from '../ui/Spinner'

// Rule-based explanation built from the priority score parts (feature 51). No LLM.
export default function WhyTaskDrawer({ task, onClose }) {
  const { data, loading, error } = useAsync(() => getWhy(task.task_id), [task.task_id])
  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-navy-900/40" onClick={onClose}>
      <aside
        role="dialog"
        aria-label="Why this task"
        onClick={(e) => e.stopPropagation()}
        className="h-full w-full max-w-sm overflow-y-auto bg-white p-6 shadow-card"
      >
        <h2 className="text-lg font-bold text-navy">Why this task?</h2>
        <p className="mt-1 text-[13px] text-ink/70">{task.title}</p>
        {loading && <Spinner />}
        {error && (
          <Alert tone="error" className="mt-4">
            {error.message}
          </Alert>
        )}
        {data && (
          <>
            <p className="mt-4 text-[13.5px] leading-relaxed text-ink">{data.summary}</p>
            <ul className="mt-4 space-y-2">
              {data.parts?.map((p) => (
                <li
                  key={p.label}
                  className="flex items-center justify-between rounded-lg bg-mist px-3 py-2 text-[12.5px]"
                >
                  <span className="font-medium text-navy">{p.label}</span>
                  <span className="text-ink/70">{p.value}</span>
                </li>
              ))}
            </ul>
          </>
        )}
        <Button variant="outline" className="mt-6" onClick={onClose}>
          Close
        </Button>
      </aside>
    </div>
  )
}
