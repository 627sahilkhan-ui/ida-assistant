import { useState } from 'react'
import { Check, RotateCcw, ShieldAlert, X, Loader2, ArrowRight } from 'lucide-react'

const NODES = [
  { id: 'planner', label: 'Planner', sub: 'Codebase MCP context' },
  { id: 'approval', label: 'Human Approval', sub: 'Diff checkpoint' },
  { id: 'coder', label: 'Coder', sub: 'codebase_write_file' },
  { id: 'tester', label: 'Tester', sub: 'unittest runner' },
  { id: 'documenter', label: 'Documenter', sub: 'Markdown report' },
]

export default function WorkflowDemo() {
  const [state, setState] = useState(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  async function callWorkflow(action) {
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/workflow', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      setState(data)
    } catch (err) {
      setError(err.message || 'Workflow request failed')
    } finally {
      setLoading(false)
    }
  }

  function isNodeActive(id) {
    if (!state) return false
    if (state.status === 'awaiting_approval') return id === 'planner' || id === 'approval'
    if (state.status === 'rejected') return id === 'planner' || id === 'approval' || id === 'documenter'
    if (state.status === 'completed') return true
    return false
  }

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-borderdim bg-surface/90 p-5 sm:p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-5">
          <div>
            <h2 className="font-display font-bold text-lg text-white tracking-wide">
              Interactive Phase 3 Multi-Agent Workflow
            </h2>
            <p className="font-mono text-xs text-zinc-400 mt-1">
              Sandbox demo of <span className="text-cyanaccent">calculator.py</span> bug fix with human-in-the-loop diff approval &amp; conditional retry loop.
            </p>
          </div>
          <button
            onClick={() => callWorkflow('plan')}
            disabled={loading}
            className="inline-flex items-center gap-2 rounded bg-cyanaccent text-obsidian font-mono font-semibold text-xs tracking-wider uppercase px-4 py-2.5 hover:brightness-110 disabled:opacity-50 transition"
          >
            {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <RotateCcw className="w-3.5 h-3.5" />}
            {state ? 'Restart Demo' : 'Start Workflow Demo'}
          </button>
        </div>

        {/* Visual state graph */}
        <div className="flex flex-wrap items-center gap-2 py-3">
          {NODES.map((node, i) => {
            const active = isNodeActive(node.id)
            const paused = state?.status === 'awaiting_approval' && node.id === 'approval'
            return (
              <div key={node.id} className="flex items-center gap-2">
                <div
                  className={`rounded border px-3.5 py-2.5 min-w-[130px] transition ${
                    paused
                      ? 'border-amberaccent bg-amberaccent/10 shadow-[0_0_16px_rgba(255,170,0,0.2)]'
                      : active
                      ? 'border-cyanaccent/60 bg-cyanaccent/10'
                      : 'border-borderdim bg-obsidian/70'
                  }`}
                >
                  <div className={`font-mono text-xs font-semibold ${paused ? 'text-amberaccent' : active ? 'text-cyanaccent' : 'text-zinc-400'}`}>
                    {node.label}
                  </div>
                  <div className="font-mono text-[10px] text-zinc-500 mt-0.5">{node.sub}</div>
                </div>
                {i < NODES.length - 1 && <ArrowRight className="w-4 h-4 text-zinc-600 hidden sm:block" />}
              </div>
            )
          })}
        </div>

        <p className="font-mono text-[10px] tracking-widest text-zinc-500 mt-2">
          CONDITIONAL EDGE: IF TESTS FAIL &amp; ATTEMPT &lt; MAX_ATTEMPTS → LOOP BACK TO CODER
        </p>
      </section>

      {error && (
        <div className="rounded border border-redaccent/40 bg-redaccent/10 px-4 py-3 font-mono text-xs text-red-300">
          {error}
        </div>
      )}

      {state?.status === 'awaiting_approval' && (
        <section className="rounded-lg border border-amberaccent/40 bg-surface/90 p-5 sm:p-6 space-y-4">
          <div className="flex items-center gap-2 text-amberaccent">
            <ShieldAlert className="w-5 h-5" />
            <h3 className="font-display font-bold text-base tracking-wide">
              Paused at Human Approval Checkpoint
            </h3>
            <span className="ml-auto font-mono text-[10px] text-zinc-500">
              thread: {state.threadId}
            </span>
          </div>

          {state.proposed_edits?.map((edit) => (
            <div key={edit.path} className="rounded border border-borderdim bg-obsidian overflow-hidden">
              <div className="px-4 py-2 border-b border-borderdim font-mono text-xs text-zinc-300 flex justify-between">
                <span>{edit.path}</span>
                <span className="text-zinc-500">{edit.summary}</span>
              </div>
              <pre className="p-4 overflow-x-auto font-mono text-xs leading-relaxed">
                {edit.diff_preview.split('\n').map((line, i) => (
                  <div
                    key={i}
                    className={
                      line.startsWith('+') && !line.startsWith('+++')
                        ? 'text-emerald-400 bg-emerald-500/10'
                        : line.startsWith('-') && !line.startsWith('---')
                        ? 'text-red-400 bg-red-500/10'
                        : line.startsWith('@@')
                        ? 'text-cyanaccent'
                        : 'text-zinc-400'
                    }
                  >
                    {line}
                  </div>
                ))}
              </pre>
            </div>
          ))}

          <div className="flex flex-wrap gap-3">
            <button
              onClick={() => callWorkflow('approve')}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded bg-emerald-500 text-obsidian font-mono font-semibold text-xs tracking-wider uppercase px-5 py-2.5 hover:brightness-110 transition"
            >
              <Check className="w-4 h-4" /> Approve &amp; Run Coder ↔ Tester
            </button>
            <button
              onClick={() => callWorkflow('reject')}
              disabled={loading}
              className="inline-flex items-center gap-2 rounded border border-redaccent/60 bg-redaccent/10 text-red-300 font-mono font-semibold text-xs tracking-wider uppercase px-5 py-2.5 hover:bg-redaccent/20 transition"
            >
              <X className="w-4 h-4" /> Reject (Modify Zero Files)
            </button>
          </div>
        </section>
      )}

      {state && (
        <section className="rounded-lg border border-borderdim bg-surface/90 p-5 sm:p-6">
          <div className="flex items-center justify-between mb-4 pb-3 border-b border-borderdim">
            <h3 className="font-display font-bold text-white tracking-wide">Execution Log</h3>
            <span
              className={`font-mono text-[10px] uppercase tracking-widest px-2.5 py-1 rounded border ${
                state.status === 'completed'
                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-400'
                  : state.status === 'rejected'
                  ? 'border-redaccent/40 bg-redaccent/10 text-red-300'
                  : 'border-amberaccent/40 bg-amberaccent/10 text-amberaccent'
              }`}
            >
              {state.status} · attempts: {state.attempt}
            </span>
          </div>
          <div className="space-y-2 font-mono text-xs">
            {(state.messages || []).map((msg, i) => (
              <div
                key={i}
                className={`px-3 py-2 rounded border border-borderdim bg-obsidian/70 ${
                  msg.includes('FAILED')
                    ? 'text-red-300 border-redaccent/30'
                    : msg.includes('PASSED')
                    ? 'text-emerald-400 border-emerald-500/30'
                    : msg.includes('Conditional Edge')
                    ? 'text-amberaccent border-amberaccent/30'
                    : 'text-zinc-300'
                }`}
              >
                {msg}
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  )
}
