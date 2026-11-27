import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import { Users, Send, ChevronDown, ChevronRight, ShieldAlert } from 'lucide-react'

const LENS_NAMES = {
  grow: 'GROW (action)',
  solution_focused: 'Solution-focused',
  act: 'Values & acceptance',
  challenger: 'Challenger',
}

function CouncilDrafts({ drafts }) {
  const [open, setOpen] = useState(false)
  if (!drafts?.length) return null
  return (
    <div className="mt-2 text-xs">
      <button onClick={() => setOpen(!open)} className="flex items-center gap-1 text-teal-700 hover:text-teal-900">
        {open ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <Users size={14} /> Show the council ({drafts.length} perspectives)
      </button>
      {open && (
        <div className="mt-2 grid gap-2 md:grid-cols-2">
          {drafts.map((d) => (
            <div key={d.lens} className="bg-stone-50 border border-stone-200 rounded-lg p-2">
              <div className="font-medium text-stone-700">{LENS_NAMES[d.lens] || d.lens}</div>
              <div className="text-stone-400 mb-1">{d.model}</div>
              <div className="whitespace-pre-wrap text-stone-600">{d.draft || d.error}</div>
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

export default function Chat({ session, onSend, onEnd, busy }) {
  const [text, setText] = useState('')
  const [council, setCouncil] = useState(false)
  const bottom = useRef(null)
  const active = session?.status === 'active'

  useEffect(() => { bottom.current?.scrollIntoView({ behavior: 'smooth' }) }, [session?.messages?.length, busy])

  const submit = (e) => {
    e.preventDefault()
    if (!text.trim() || busy) return
    onSend(text.trim(), council ? 'council' : 'single')
    setText('')
  }

  if (!session) {
    return <div className="flex-1 flex items-center justify-center text-stone-400">Start a session to begin.</div>
  }

  return (
    <div className="flex-1 flex flex-col min-w-0">
      <div className="flex items-center justify-between px-6 py-3 border-b border-stone-200 bg-white">
        <div className="text-sm text-stone-500">
          Session #{session.id} · {new Date(session.started_at).toLocaleString()} · <span className="font-medium">{session.status}</span>
        </div>
        {active && (
          <button onClick={onEnd} disabled={busy}
            className="text-sm px-3 py-1.5 rounded-lg border border-stone-300 hover:bg-stone-100 disabled:opacity-50">
            End session &amp; reflect
          </button>
        )}
      </div>

      <div className="flex-1 overflow-y-auto px-6 py-4 space-y-4">
        {session.messages.map((m) => (
          <div key={m.id} className={`flex ${m.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            <div className={`max-w-2xl rounded-2xl px-4 py-3 ${
              m.role === 'user' ? 'bg-teal-700 text-white'
                : m.mode === 'safety' ? 'bg-amber-50 border border-amber-300'
                : 'bg-white border border-stone-200'}`}>
              {m.mode === 'safety' && <div className="flex items-center gap-1 text-amber-700 text-xs mb-1"><ShieldAlert size={14} /> Safety response</div>}
              <div className="prose prose-sm max-w-none [&_p]:my-1">
                <ReactMarkdown>{m.content}</ReactMarkdown>
              </div>
              {m.role === 'coach' && m.mode === 'council' && <CouncilDrafts drafts={m.details?.drafts} />}
            </div>
          </div>
        ))}
        {busy && <div className="text-sm text-stone-400 italic">{council ? 'The council is deliberating…' : 'Coach is thinking…'}</div>}
        {session.status === 'reflecting' && <div className="text-sm text-teal-700 italic">The council is reflecting on this session and updating the brain…</div>}
        {session.summary && session.status !== 'active' && (
          <div className="text-sm bg-teal-50 border border-teal-200 rounded-lg p-3"><b>Session summary:</b> {session.summary}</div>
        )}
        <div ref={bottom} />
      </div>

      {active && (
        <form onSubmit={submit} className="border-t border-stone-200 bg-white p-4 flex gap-2 items-end">
          <label className="flex items-center gap-2 text-sm text-stone-600 select-none pb-2" title="Run the full council for this reply (slower, deeper)">
            <input type="checkbox" checked={council} onChange={(e) => setCouncil(e.target.checked)} />
            <Users size={16} /> Council
          </label>
          <textarea value={text} onChange={(e) => setText(e.target.value)} rows={2}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) submit(e) }}
            placeholder="Write to your coach…"
            className="flex-1 resize-none border border-stone-300 rounded-xl px-3 py-2 focus:outline-none focus:ring-2 focus:ring-teal-600" />
          <button disabled={busy || !text.trim()} className="bg-teal-700 text-white rounded-xl p-3 disabled:opacity-40"><Send size={18} /></button>
        </form>
      )}
    </div>
  )
}
