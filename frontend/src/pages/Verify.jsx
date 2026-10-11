import { useEffect, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { Loader2, XCircle } from 'lucide-react'
import { post } from '../lib/api'
import { Button } from '../components/ui'
export default function Verify({ onAuth }) {
  const [q] = useSearchParams(), nav = useNavigate(), [err, setErr] = useState('')
  useEffect(() => { post('/api/auth/verify', { token: q.get('token') || '' }).then(r => { onAuth(r.token, r.name); nav('/') }).catch(e => setErr(e.message)) }, [])
  return <div className="min-h-[60vh] grid place-items-center px-4"><div className="text-center max-w-md">
    {err ? <><XCircle size={48} className="mx-auto text-danger" /><h1 className="text-2xl mt-3">We could not verify your email</h1><p className="text-ink-soft mt-2">{err}</p><Link to="/login"><Button className="mt-4">Go to log in</Button></Link></>
      : <><Loader2 size={48} className="mx-auto animate-spin text-primary" /><h1 className="text-2xl mt-3">Verifying your email</h1></>}</div></div>
}
