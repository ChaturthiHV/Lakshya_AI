import { useNavigate } from 'react-router-dom'
import { api } from './api'
import { useApp } from './context/AppContext'

/**
 * "I already know this" on a skill that is in the student's gap.
 * The skill is recorded as selected but stays a gap; this opens its quiz on the Skills page
 * (hard-heavy verification quiz). Passing it moves the skill to "known" everywhere.
 */
export function useVerifySkill() {
  const { toast, setQuizRequest } = useApp()
  const navigate = useNavigate()
  return async (skillId) => {
    try {
      const r = await api(`/api/student/career/skills/${skillId}/claim`, { method: 'POST' })
      setQuizRequest({ skillId, mode: r.quiz_mode })
      navigate('/skills')
    } catch (ex) {
      toast(ex.message)
    }
  }
}
