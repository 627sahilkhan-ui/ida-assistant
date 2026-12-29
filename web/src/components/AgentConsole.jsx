import { useState } from 'react'
import { CheckCircle2, XCircle, Loader2, Play, Sparkles, Clock } from 'lucide-react'

const SAMPLE_PROMPTS = [
  'Inspect my GitHub portfolio repo and recent commits and summarize my progress',
  'Inspect JIRA project KAN and list all current tasks',
  'Check GitHub repo, JIRA tasks, and search docs for security guardrails',
  'Summarize the system architecture and API endpoints from docs',
]

function SimpleMarkdown({ text }) {
  if (!text) return null
  return (
    <div className="space-y-2 text-sm text-zinc-200 leading-relaxed font-sans">
      {text.split('\n').map((line, i) => {
        const trimmed = line.trim()
        if (!trimmed) return <div key={i} className="h-1" />
        if (trimmed.startsWith('### ')) {
          return (
            <h4 key={i} className="font-display font-semibold text-cyanaccent text-sm mt-3 tracking-wide">
              {trimmed.slice(4)}
            </h4>
          )
        }
        if (trimmed.startsWith('## ')) {
          return (
            <h3 key={i} className="font-display font-bold text-white text-base mt-3 tracking-wide">
              {trimmed.slice(3)}
            </h3>
          )
        }
        const isBullet = /^[-*]\s+/.test(trimmed)
        const content = isBullet ? trimmed.replace(/^[-*]\s+/, '') : trimmed
        const formatted = content.replace(/\*\*(.+?)\*\*/g, '$1').replace(/`(.+?)`/g, '$1')
        return isBullet ? (
          <div key={i} className="flex gap-2 pl-2 text-zinc-300">
            <span className="text-cyanaccent">›</span>
            <span>{formatted}</span>
          </div>
        ) : (
          <p key={i} className="text-zinc-300">{formatted}</p>
        )
      })}
    </div>
  )
}

export default function AgentConsole() {
  const [task, setTask] = useState(SAMPLE_PROMPTS[0])
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')

  async function runTask(promptText) {
    const query = (promptText ?? task).trim()
    if (!query || loading) return
    setLoading(true)
    setError('')
    try {
      const res = await fetch('/api/agent', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ task: query }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      setResult(data)
    } catch (err) {
      setError(err.message || 'Failed to run agent')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="space-y-6">
      <section className="rounded-lg border border-borderdim bg-surface/90 p-5 sm:p-6">
        <div className="flex items-center gap-2 mb-3">
          <Sparkles className="w-4 h-4 text-cyanaccent" />
          <h2 className="font-display font-bold text-lg tracking-wide text-white">
            Live Agent Task Runner
          </h2>
          <span className="ml-auto font-mono text-[10px] tracking-widest uppercase text-zinc-500">
            Read-Only Public Mode
          </span>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault()
            runTask()
          }}
          className="flex flex-col sm:flex-row gap-3"
        >
          <input
            value={task}
            onChange={(e) => setTask(e.target.value)}
            placeholder="Ask IDA to inspect GitHub, JIRA, or docs..."
            className="flex-1 rounded border border-borderdim bg-obsidian px-4 py-3 font-mono text-xs sm:text-sm text-white placeholder:text-zinc-600 focus:outline-none focus:border-cyanaccent"
          />
          <button
            type="submit"
            disabled={loading || !task.trim()}
            className="inline-flex items-center justify-center gap-2 rounded bg-cyanaccent text-obsidian font-mono font-semibold text-xs tracking-wider uppercase px-5 py-3 hover:brightness-110 disabled:opacity-50 transition"
          >
            {loading ? <Loader2 className="w-4 h-4 animate-spin" /> : <Play className="w-4 h-4" />}
            {loading ? 'Running...' : 'Run Agent'}
          </button>
        </form>

        <div className="flex flex-wrap gap-2 mt-4">
          {SAMPLE_PROMPTS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => {
                setTask(p)
                runTask(p)
              }}
              className="text-left font-mono text-[11px] px-3 py-1.5 rounded border border-borderdim bg-obsidian/70 text-zinc-400 hover:text-cyanaccent hover:border-cyanaccent/40 transition"
            >
              {p}
            </button>
          ))}
        </div>
      </section>

      {error && (
        <div className="rounded border border-redaccent/40 bg-redaccent/10 px-4 py-3 font-mono text-xs text-red-300">
          Error: {error}
        </div>
      )}

      {result && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 rounded-lg border border-borderdim bg-surface/90 p-5 sm:p-6">
            <div className="flex items-center justify-between gap-2 mb-4 pb-3 border-b border-borderdim">
              <h3 className="font-display font-bold text-white tracking-wide">
                Synthesized Answer
              </h3>
              <span className="font-mono text-[10px] uppercase tracking-widest px-2 py-0.5 rounded border border-cyanaccent/40 bg-cyanaccent/10 text-cyanaccent">
                backend: {result.backend}
              </span>
            </div>
            <SimpleMarkdown text={result.summary} />
          </div>

          <div className="rounded-lg border border-borderdim bg-surface/90 p-5">
            <h3 className="font-display font-bold text-white tracking-wide mb-4 pb-3 border-b border-borderdim">
              Tool Execution Trace ({result.trace?.length || 0})
            </h3>
            <div className="space-y-3">
              {(result.trace || []).map((step) => (
                <div
                  key={`${step.step}-${step.tool}`}
                  className="rounded border border-borderdim bg-obsidian/80 p-3 space-y-1.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      {step.ok ? (
                        <CheckCircle2 className="w-4 h-4 text-cyanaccent flex-shrink-0" />
                      ) : (
                        <XCircle className="w-4 h-4 text-redaccent flex-shrink-0" />
                      )}
                      <span className="font-mono text-xs text-white font-medium">{step.tool}</span>
                    </div>
                    <span className="inline-flex items-center gap-1 font-mono text-[10px] text-zinc-500">
                      <Clock className="w-3 h-3" /> {step.durationMs}ms
                    </span>
                  </div>
                  <p className="text-xs text-zinc-400 pl-6">{step.title}</p>
                  {!step.ok && (
                    <p className="font-mono text-[11px] text-red-400 pl-6">{step.error}</p>
                  )}
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
