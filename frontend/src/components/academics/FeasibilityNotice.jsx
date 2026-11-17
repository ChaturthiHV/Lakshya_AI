import Alert from '../ui/Alert'

// result: { feasible, required_hours, available_hours, message } (feature 12)
export default function FeasibilityNotice({ result }) {
  if (!result) return null
  return (
    <Alert tone={result.feasible ? 'success' : 'warning'}>
      <p className="font-semibold">
        {result.feasible ? 'This goal looks achievable.' : 'This goal may be unrealistic by that date.'}
      </p>
      <p className="mt-1">
        Needs about {result.required_hours} h of study; you have about {result.available_hours} h available.
        {result.message && ` ${result.message}`}
      </p>
    </Alert>
  )
}
