import { useEffect, useState } from 'react'

const SERVERS = ['all', 'github', 'codebase', 'docs', 'jira']

export default function ToolsPanel() {
  const [tools, setTools] = useState([])
  const [filter, setFilter] = useState('all')

  useEffect(() => {
    fetch('/api/tools')
      .then((r) => r.json())
      .then((d) => setTools(d.tools || []))
      .catch(() => {})
  }, [])

  const visible = filter === 'all' ? tools : tools.filter((t) => t.server === filter)

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="font-display font-bold text-lg text-white tracking-wide">
            MCP Tool Registry ({visible.length})
          </h2>
          <p className="font-mono text-xs text-zinc-500 mt-0.5">
            All 22 standardized tools exposed across 4 MCP servers.
          </p>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {SERVERS.map((s) => (
            <button
              key={s}
              onClick={() => setFilter(s)}
              className={`px-3 py-1.5 rounded font-mono text-[11px] uppercase tracking-wider border transition ${
                filter === s
                  ? 'border-cyanaccent/50 bg-cyanaccent/10 text-cyanaccent'
                  : 'border-borderdim bg-surface text-zinc-400 hover:text-white'
              }`}
            >
              {s}
            </button>
          ))}
        </div>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
        {visible.map((tool) => (
          <div
            key={tool.name}
            className="rounded-lg border border-borderdim bg-surface/90 p-4 hover:border-cyanaccent/30 transition"
          >
            <div className="flex items-center justify-between gap-2">
              <span className="font-mono text-xs font-semibold text-white">{tool.name}</span>
              <div className="flex items-center gap-1.5">
                <span className="font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border border-borderdim text-zinc-400">
                  {tool.server}
                </span>
                <span
                  className={`font-mono text-[10px] uppercase px-1.5 py-0.5 rounded border ${
                    tool.mode === 'write'
                      ? 'border-redaccent/40 bg-redaccent/10 text-red-300'
                      : 'border-cyanaccent/40 bg-cyanaccent/10 text-cyanaccent'
                  }`}
                >
                  {tool.mode}
                </span>
              </div>
            </div>
            <p className="text-xs text-zinc-400 mt-2">{tool.description}</p>
            {tool.params?.length > 0 && (
              <div className="flex flex-wrap gap-1.5 mt-3">
                {tool.params.map((p) => (
                  <span key={p} className="font-mono text-[10px] px-2 py-0.5 rounded bg-obsidian border border-borderdim text-zinc-500">
                    {p}
                  </span>
                ))}
              </div>
            )}
          </div>
        ))}
      </div>
    </div>
  )
}
