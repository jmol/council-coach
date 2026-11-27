import { useCallback, useEffect, useState } from 'react'
import { LogOut, Plus } from 'lucide-react'
import { api } from './api'
import { useAuth } from './auth/AuthContext'
import Auth from './components/Auth'
import Chat from './components/Chat'
import BrainInspector from './components/BrainInspector'

export default function App() {
  const { token, logout } = useAuth()
  const [sessions, setSessions] = useState([])
  const [current, setCurrent] = useState(null)
  const [brain, setBrain] = useState(null)
  const [versions, setVersions] = useState([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(null)

  const call = useCallback(async (path, opts = {}) => {
    try {
      return await api(path, { token, ...opts })
    } catch (e) {
      if (e.status === 401) logout()
      setError(e.message)
      throw e
    }
  }, [token, logout])

  const refreshBrain = useCallback(async () => {
    const [b, v] = await Promise.all([call('/api/brain'), call('/api/brain/versions')])
    setBrain(b)
    setVersions(v)
  }, [call])

  const refreshSessions = useCallback(async () => setSessions(await call('/api/sessions')), [call])

  useEffect(() => {
    if (!token) return
    // eslint-disable-next-line react-hooks/set-state-in-effect -- initial data load
    refreshSessions().catch(() => {})
    refreshBrain().catch(() => {})
  }, [token, refreshSessions, refreshBrain])

  // Poll while the council reflects, then reload brain.
  useEffect(() => {
    if (current?.status !== 'reflecting') return
    const t = setInterval(async () => {
      const s = await call(`/api/sessions/${current.id}`)
      if (s.status !== 'reflecting') {
        setCurrent(s)
        refreshBrain()
        refreshSessions()
      }
    }, 3000)
    return () => clearInterval(t)
  }, [current, call, refreshBrain, refreshSessions])

  if (!token) return <Auth />

  const startSession = async () => {
    setBusy(true)
    try {
      setCurrent(await call('/api/sessions', { method: 'POST' }))
      refreshSessions()
    } finally { setBusy(false) }
  }

  const openSession = async (id) => setCurrent(await call(`/api/sessions/${id}`))

  const send = async (content, mode) => {
    const optimistic = { id: `tmp-${Date.now()}`, role: 'user', content, mode }
    setCurrent((s) => ({ ...s, messages: [...s.messages, optimistic] }))
    setBusy(true)
    try {
      await call(`/api/sessions/${current.id}/messages`, { method: 'POST', body: { content, mode } })
      setCurrent(await call(`/api/sessions/${current.id}`))
    } catch { /* error shown */ } finally { setBusy(false) }
  }

  const endSession = async () => {
    await call(`/api/sessions/${current.id}/end`, { method: 'POST' })
    setCurrent(await call(`/api/sessions/${current.id}`))
  }

  const editBrain = async (ops, note) => {
    await call('/api/brain/edit', { method: 'POST', body: { ops, note } })
    refreshBrain()
  }

  const restore = async (version) => {
    if (!window.confirm(`Restore brain version ${version}? (creates a new version)`)) return
    await call(`/api/brain/restore/${version}`, { method: 'POST' })
    refreshBrain()
  }

  return (
    <div className="h-screen flex">
      <nav className="w-60 shrink-0 border-r border-stone-200 bg-stone-100 flex flex-col">
        <div className="p-4 font-semibold">Council Coach</div>
        <button onClick={startSession} disabled={busy}
          className="mx-3 mb-3 flex items-center justify-center gap-1 bg-teal-700 text-white rounded-lg py-2 text-sm disabled:opacity-50">
          <Plus size={16} /> New session
        </button>
        <div className="flex-1 overflow-y-auto px-2">
          {sessions.map((s) => (
            <button key={s.id} onClick={() => openSession(s.id)}
              className={`w-full text-left rounded-lg px-2 py-2 text-sm mb-1 ${current?.id === s.id ? 'bg-white shadow-sm' : 'hover:bg-stone-200'}`}>
              <div className="flex justify-between"><span>#{s.id}</span><span className="text-xs text-stone-400">{s.status}</span></div>
              <div className="text-xs text-stone-500 truncate">{s.summary || new Date(s.started_at).toLocaleDateString()}</div>
            </button>
          ))}
        </div>
        <button onClick={logout} className="m-3 flex items-center gap-1 text-sm text-stone-500 hover:text-stone-800">
          <LogOut size={14} /> Log out
        </button>
      </nav>

      <main className="flex-1 flex flex-col min-w-0">
        {error && (
          <div className="bg-red-50 text-red-700 text-sm px-4 py-2 flex justify-between">
            {error}<button onClick={() => setError(null)}>×</button>
          </div>
        )}
        <Chat session={current} onSend={send} onEnd={endSession} busy={busy} />
      </main>

      <BrainInspector brain={brain} versions={versions} onEdit={editBrain} onRestore={restore} />
    </div>
  )
}
