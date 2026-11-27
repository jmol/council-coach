import { useState } from 'react'
import { api } from '../api'
import { useAuth } from '../auth/AuthContext'

export default function Auth() {
  const { login } = useAuth()
  const [mode, setMode] = useState('login')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [fullName, setFullName] = useState('')
  const [error, setError] = useState(null)

  const submit = async (e) => {
    e.preventDefault()
    setError(null)
    try {
      const body = mode === 'signup' ? { email, password, full_name: fullName } : { email, password }
      const data = await api(`/api/auth/${mode}`, { method: 'POST', body })
      login(data.access_token, data.user)
    } catch (err) {
      setError(err.message)
    }
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm bg-white rounded-2xl shadow-sm border border-stone-200 p-8 space-y-4">
        <div>
          <h1 className="text-2xl font-semibold">Council Coach</h1>
          <p className="text-sm text-stone-500">A coach that remembers, backed by a council of perspectives.</p>
        </div>
        {mode === 'signup' && (
          <input className="w-full border border-stone-300 rounded-lg px-3 py-2" placeholder="Name"
            value={fullName} onChange={(e) => setFullName(e.target.value)} />
        )}
        <input className="w-full border border-stone-300 rounded-lg px-3 py-2" placeholder="Email" type="email"
          value={email} onChange={(e) => setEmail(e.target.value)} required />
        <input className="w-full border border-stone-300 rounded-lg px-3 py-2" placeholder="Password" type="password"
          value={password} onChange={(e) => setPassword(e.target.value)} required />
        {error && <p className="text-sm text-red-600">{error}</p>}
        <button className="w-full bg-teal-700 hover:bg-teal-800 text-white rounded-lg py-2 font-medium">
          {mode === 'login' ? 'Log in' : 'Create account'}
        </button>
        <button type="button" className="w-full text-sm text-stone-500 hover:text-stone-800"
          onClick={() => setMode(mode === 'login' ? 'signup' : 'login')}>
          {mode === 'login' ? 'No account? Sign up' : 'Have an account? Log in'}
        </button>
      </form>
    </div>
  )
}
