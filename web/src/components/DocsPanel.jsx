import { useEffect, useState } from 'react'
import { FileText, Search } from 'lucide-react'

export default function DocsPanel() {
  const [pages, setPages] = useState([])
  const [active, setActive] = useState(null)
  const [query, setQuery] = useState('')
  const [matches, setMatches] = useState(null)

  useEffect(() => {
    fetch('/api/docs')
      .then((r) => r.json())
      .then((d) => {
        const list = d.pages || []
        setPages(list)
        if (list.length) setActive(list[0])
      })
      .catch(() => {})
  }, [])

  async function runSearch(e) {
    e.preventDefault()
    if (!query.trim()) {
      setMatches(null)
      return
    }
    const res = await fetch(`/api/docs?q=${encodeURIComponent(query.trim())}`)
    const data = await res.json()
    setMatches(data.matches || [])
  }

  return (
    <div className="space-y-5">
      <form onSubmit={runSearch} className="flex gap-2">
        <div className="relative flex-1">
          <Search className="w-4 h-4 text-zinc-500 absolute left-3.5 top-1/2 -translate-y-1/2" />
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search bundled docs (e.g. MCP, security, api)..."
            className="w-full rounded border border-borderdim bg-surface pl-10 pr-4 py-2.5 font-mono text-xs text-white placeholder:text-zinc-600 focus:outline-none focus:border-cyanaccent"
          />
        </div>
        <button
          type="submit"
          className="px-4 py-2.5 rounded border border-cyanaccent/40 bg-cyanaccent/10 text-cyanaccent font-mono text-xs uppercase tracking-wider hover:bg-cyanaccent/20 transition"
        >
          Search
        </button>
      </form>

      {matches && (
        <div className="rounded-lg border border-borderdim bg-surface/90 p-4 space-y-2">
          <div className="flex justify-between items-center">
            <h3 className="font-mono text-xs text-cyanaccent">
              {matches.length} match(es) for "{query}"
            </h3>
            <button onClick={() => { setMatches(null); setQuery('') }} className="font-mono text-[10px] text-zinc-500 hover:text-white">
              Clear
            </button>
          </div>
          {matches.map((m, i) => (
            <div key={i} className="font-mono text-xs text-zinc-300 px-3 py-2 rounded bg-obsidian border border-borderdim">
              <span className="text-zinc-500">{m.path}:{m.line}</span> — {m.match}
            </div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <aside className="space-y-2">
          {pages.map((p) => (
            <button
              key={p.path}
              onClick={() => setActive(p)}
              className={`w-full text-left flex items-center gap-2 px-3 py-2.5 rounded border font-mono text-xs transition ${
                active?.path === p.path
                  ? 'border-cyanaccent/50 bg-cyanaccent/10 text-cyanaccent'
                  : 'border-borderdim bg-surface text-zinc-400 hover:text-white'
              }`}
            >
              <FileText className="w-3.5 h-3.5 flex-shrink-0" />
              <span className="truncate">{p.name}</span>
            </button>
          ))}
        </aside>

        <article className="md:col-span-3 rounded-lg border border-borderdim bg-surface/90 p-5 sm:p-6">
          {active ? (
            <pre className="whitespace-pre-wrap font-mono text-xs text-zinc-300 leading-relaxed">
              {active.content}
            </pre>
          ) : (
            <p className="font-mono text-xs text-zinc-500">Select a documentation page.</p>
          )}
        </article>
      </div>
    </div>
  )
}
