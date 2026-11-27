import { useState } from 'react'
import { Trash2, RotateCcw, Brain, History } from 'lucide-react'

const LENS_NAMES = {
  grow: 'GROW (action)',
  solution_focused: 'Solution-focused',
  act: 'Values & acceptance',
  challenger: 'Challenger',
}

const SECTIONS = [
  { key: 'goals', title: 'Goals', get: (s) => s.goals, statuses: ['active', 'achieved', 'paused', 'dropped'] },
  { key: 'commitments', title: 'Commitments', get: (s) => s.commitments, statuses: ['open', 'done', 'partial', 'stalled', 'avoided', 'dropped'] },
  { key: 'themes', title: 'Themes (observed)', get: (s) => s.themes },
  { key: 'hypotheses', title: 'Working hypotheses', get: (s) => s.hypotheses, statuses: ['open', 'supported', 'weakened', 'retired'] },
  { key: 'values', title: 'Values', get: (s) => s.values },
  { key: 'people', title: 'People', get: (s) => s.people },
  { key: 'facts', title: 'Facts', get: (s) => s.profile.facts },
  { key: 'modality_notes', title: 'What works', get: (s) => s.modality.notes },
]

function Confidence({ value }) {
  return (
    <span className="inline-block w-12 h-1.5 bg-stone-200 rounded-full align-middle" title={`confidence ${value}`}>
      <span className="block h-1.5 bg-teal-600 rounded-full" style={{ width: `${Math.round(value * 100)}%` }} />
    </span>
  )
}

function ItemRow({ section, item, onEdit }) {
  const label = item.name ? `${item.name}: ${item.text}` : item.title ? `${item.title}: ${item.text}` : item.text
  return (
    <li className="group flex items-start gap-2 py-1">
      <div className="flex-1 min-w-0">
        <div className="text-sm">
          {item.kind && <span className="text-[10px] uppercase tracking-wide text-stone-400 mr-1">{item.kind}</span>}
          {label}
        </div>
        <div className="text-[11px] text-stone-400 flex items-center gap-2">
          <span>{item.id}</span>
          <Confidence value={item.confidence} />
          {item.evidence?.length > 0 && <span>sessions {item.evidence.join(', ')}</span>}
          {item.source && <span>by {LENS_NAMES[item.source] || item.source}</span>}
        </div>
      </div>
      {section.statuses && (
        <select value={item.status} className="text-xs border border-stone-200 rounded px-1"
          onChange={(e) => onEdit([{ op: 'update', section: section.key, id: item.id, value: { status: e.target.value } }], `set ${item.id} to ${e.target.value}`)}>
          {section.statuses.map((s) => <option key={s}>{s}</option>)}
        </select>
      )}
      <button title="Remove (this is wrong)" className="opacity-0 group-hover:opacity-100 text-stone-400 hover:text-red-600"
        onClick={() => onEdit([{ op: 'remove', section: section.key, id: item.id, reason: 'user removed' }], `removed ${item.id}`)}>
        <Trash2 size={14} />
      </button>
    </li>
  )
}

function StateView({ state, onEdit }) {
  const w = state.modality.lens_weights
  return (
    <div className="space-y-5">
      {state.profile.summary && <p className="text-sm text-stone-600">{state.profile.summary}</p>}

      <div>
        <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-500 mb-2">Lens mix (what works)</h3>
        {Object.entries(w).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
          <div key={k} className="flex items-center gap-2 text-sm">
            <span className="w-36 truncate">{LENS_NAMES[k] || k}</span>
            <span className="flex-1 h-2 bg-stone-200 rounded-full"><span className="block h-2 bg-teal-600 rounded-full" style={{ width: `${v * 100}%` }} /></span>
            <span className="w-10 text-right text-xs text-stone-500">{Math.round(v * 100)}%</span>
          </div>
        ))}
        <div className="text-xs text-stone-500 mt-1">Challenge level: {state.modality.challenge_level.toFixed(1)}</div>
      </div>

      {state.coaching_plan.next_focus && (
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-500 mb-1">Next focus</h3>
          <p className="text-sm">{state.coaching_plan.next_focus}</p>
          {state.coaching_plan.open_questions.map((q, i) => <p key={i} className="text-xs text-stone-500">? {q}</p>)}
        </div>
      )}

      {SECTIONS.map((sec) => {
        const items = sec.get(state)
        if (!items?.length) return null
        return (
          <div key={sec.key}>
            <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-500 mb-1">{sec.title}</h3>
            <ul className="divide-y divide-stone-100">
              {items.map((it) => <ItemRow key={it.id} section={sec} item={it} onEdit={onEdit} />)}
            </ul>
          </div>
        )
      })}

      {state.session_log.length > 0 && (
        <div>
          <h3 className="text-xs font-semibold uppercase tracking-wide text-stone-500 mb-1">Session log</h3>
          {[...state.session_log].reverse().map((s) => (
            <div key={s.session_id} className="text-sm py-1">
              <span className="text-stone-400">#{s.session_id} {s.date}</span> {s.summary}
              {s.mood_shift && <span className="text-xs text-stone-400"> ({s.mood_shift})</span>}
            </div>
          ))}
        </div>
      )}
    </div>
  )
}

function HistoryView({ versions, onRestore }) {
  return (
    <ul className="space-y-3">
      {versions.map((v) => (
        <li key={v.version} className="text-sm border border-stone-200 rounded-lg p-2 bg-white">
          <div className="flex items-center justify-between">
            <span className="font-medium">v{v.version} · {v.author}</span>
            <button title="Restore this version" className="text-stone-400 hover:text-teal-700" onClick={() => onRestore(v.version)}>
              <RotateCcw size={14} />
            </button>
          </div>
          <div className="text-xs text-stone-400">{new Date(v.created_at).toLocaleString()}{v.source_session_id ? ` · session #${v.source_session_id}` : ''}</div>
          {v.note && <div className="text-xs text-stone-600 mt-1">{v.note}</div>}
          {v.ops?.length > 0 && (
            <ul className="mt-1 text-[11px] text-stone-500 space-y-0.5">
              {v.ops.map((op, i) => (
                <li key={i}><b>{op.op}</b> {op.section || op.field}{op.id ? ` ${op.id}` : ''}{op.value?.text ? `: ${op.value.text}` : op.value?.status ? ` → ${op.value.status}` : ''}</li>
              ))}
            </ul>
          )}
        </li>
      ))}
    </ul>
  )
}

export default function BrainInspector({ brain, versions, onEdit, onRestore }) {
  const [tab, setTab] = useState('state')
  if (!brain) return null
  return (
    <aside className="w-[380px] shrink-0 border-l border-stone-200 bg-white flex flex-col">
      <div className="px-4 pt-3 border-b border-stone-200">
        <h2 className="font-semibold">What my coach knows about me</h2>
        <p className="text-xs text-stone-500 mb-2">Version {brain.version}. Correct anything that's wrong; the coach uses this.</p>
        <div className="flex gap-4 text-sm">
          {[['state', Brain, 'Brain'], ['history', History, 'History']].map(([k, TabIcon, label]) => (
            <button key={k} onClick={() => setTab(k)}
              className={`flex items-center gap-1 pb-2 border-b-2 ${tab === k ? 'border-teal-700 text-teal-800' : 'border-transparent text-stone-500'}`}>
              <TabIcon size={14} /> {label}
            </button>
          ))}
        </div>
      </div>
      <div className="flex-1 overflow-y-auto p-4">
        {tab === 'state' ? <StateView state={brain.state} onEdit={onEdit} /> : <HistoryView versions={versions} onRestore={onRestore} />}
      </div>
    </aside>
  )
}
