import { useEffect, useState } from 'react'
import { ExternalLink, GitCommit, Lock, RefreshCw, Loader2 } from 'lucide-react'

export default function IntegrationsPanel({ status }) {
  const [gh, setGh] = useState(null)
  const [jr, setJr] = useState(null)
  const [ghErr, setGhErr] = useState('')
  const [jrErr, setJrErr] = useState('')
  const [loading, setLoading] = useState(true)

  // Passcode-protected write action state
  const [writeAction, setWriteAction] = useState('github_create_issue')
  const [passcode, setPasscode] = useState('')
  const [field1, setField1] = useState('')
  const [field2, setField2] = useState('')
  const [writeBusy, setWriteBusy] = useState(false)
  const [writeMsg, setWriteMsg] = useState(null)

  async function loadAll() {
    setLoading(true)
    setGhErr('')
    setJrErr('')
    const [r1, r2] = await Promise.allSettled([
      fetch('/api/github').then(async (r) => {
        const d = await r.json()
        if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`)
        return d
      }),
      fetch('/api/jira').then(async (r) => {
        const d = await r.json()
        if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`)
        return d
      }),
    ])
    if (r1.status === 'fulfilled') setGh(r1.value)
    else setGhErr(r1.reason.message)
    if (r2.status === 'fulfilled') setJr(r2.value)
    else setJrErr(r2.reason.message)
    setLoading(false)
  }

  useEffect(() => {
    loadAll()
  }, [])

  async function submitWrite(e) {
    e.preventDefault()
    setWriteBusy(true)
    setWriteMsg(null)
    let payload = {}
    if (writeAction === 'github_create_issue') payload = { title: field1, body: field2 }
    if (writeAction === 'github_comment_issue') payload = { number: Number(field1), body: field2 }
    if (writeAction === 'jira_create_issue') payload = { summary: field1, description: field2 }
    if (writeAction === 'jira_add_comment') payload = { issue_key: field1, body: field2 }
    try {
      const res = await fetch('/api/write', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ action: writeAction, passcode, payload }),
      })
      const data = await res.json()
      if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`)
      setWriteMsg({ ok: true, text: `Done! ${data.result?.url || JSON.stringify(data.result)}` })
      setField1('')
      setField2('')
      loadAll()
    } catch (err) {
      setWriteMsg({ ok: false, text: err.message })
    } finally {
      setWriteBusy(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="font-display font-bold text-lg text-white tracking-wide">
          Live GitHub &amp; JIRA Feeds
        </h2>
        <button
          onClick={loadAll}
          disabled={loading}
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded border border-borderdim bg-surface font-mono text-xs text-zinc-300 hover:border-cyanaccent/50 hover:text-cyanaccent transition"
        >
          <RefreshCw className={`w-3.5 h-3.5 ${loading ? 'animate-spin' : ''}`} /> Refresh
        </button>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        {/* GitHub card */}
        <section className="rounded-lg border border-borderdim bg-surface/90 p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-borderdim pb-3">
            <div>
              <h3 className="font-display font-bold text-white tracking-wide">GitHub MCP</h3>
              <p className="font-mono text-[11px] text-zinc-500">{gh?.repo?.full_name || status?.github?.owner + '/' + status?.github?.repo}</p>
            </div>
            {gh?.repo?.url && (
              <a href={gh.repo.url} target="_blank" rel="noopener noreferrer" className="text-cyanaccent hover:underline font-mono text-xs inline-flex items-center gap-1">
                Open <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
          {ghErr && <p className="font-mono text-xs text-red-400">{ghErr}</p>}
          {gh && (
            <>
              <div className="grid grid-cols-3 gap-2 font-mono text-center">
                <div className="rounded border border-borderdim bg-obsidian p-2">
                  <div className="text-cyanaccent font-bold">{gh.commits.length}</div>
                  <div className="text-[10px] text-zinc-500">COMMITS</div>
                </div>
                <div className="rounded border border-borderdim bg-obsidian p-2">
                  <div className="text-white font-bold">{gh.issues.length}</div>
                  <div className="text-[10px] text-zinc-500">ISSUES</div>
                </div>
                <div className="rounded border border-borderdim bg-obsidian p-2">
                  <div className="text-white font-bold">{gh.pullRequests.length}</div>
                  <div className="text-[10px] text-zinc-500">PRS</div>
                </div>
              </div>
              <div className="space-y-2">
                {gh.commits.map((c) => (
                  <a
                    key={c.sha}
                    href={c.url}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex items-start gap-2.5 rounded border border-borderdim bg-obsidian/70 hover:border-cyanaccent/40 p-2.5 transition"
                  >
                    <GitCommit className="w-4 h-4 text-cyanaccent mt-0.5 flex-shrink-0" />
                    <div className="min-w-0">
                      <div className="text-xs text-zinc-200 truncate">{c.message}</div>
                      <div className="font-mono text-[10px] text-zinc-500">
                        {c.sha.slice(0, 7)} · {c.author}
                      </div>
                    </div>
                  </a>
                ))}
              </div>
            </>
          )}
        </section>

        {/* JIRA card */}
        <section className="rounded-lg border border-borderdim bg-surface/90 p-5 space-y-4">
          <div className="flex items-center justify-between border-b border-borderdim pb-3">
            <div>
              <h3 className="font-display font-bold text-white tracking-wide">JIRA MCP</h3>
              <p className="font-mono text-[11px] text-zinc-500">
                {jr?.project ? `${jr.project.name} (${jr.project.key})` : status?.jira?.project || 'Not configured'}
              </p>
            </div>
            {jr?.project?.url && (
              <a href={jr.project.url} target="_blank" rel="noopener noreferrer" className="text-cyanaccent hover:underline font-mono text-xs inline-flex items-center gap-1">
                Open <ExternalLink className="w-3 h-3" />
              </a>
            )}
          </div>
          {jrErr && <p className="font-mono text-xs text-amber-300">{jrErr}</p>}
          {jr && (
            <div className="space-y-2">
              {jr.issues.map((issue) => (
                <a
                  key={issue.key}
                  href={issue.url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="flex items-center justify-between gap-2 rounded border border-borderdim bg-obsidian/70 hover:border-cyanaccent/40 p-3 transition"
                >
                  <div className="min-w-0">
                    <div className="font-mono text-[11px] text-cyanaccent">{issue.key} · {issue.priority}</div>
                    <div className="text-xs text-zinc-200 truncate mt-0.5">{issue.summary}</div>
                  </div>
                  <span className="font-mono text-[10px] px-2 py-0.5 rounded border border-borderdim text-zinc-400 whitespace-nowrap">
                    {issue.status}
                  </span>
                </a>
              ))}
            </div>
          )}
        </section>
      </div>

      {/* Passcode-Protected Write Actions */}
      <section className="rounded-lg border border-borderdim bg-surface/90 p-5 sm:p-6 space-y-4">
        <div className="flex items-center gap-2">
          <Lock className="w-4 h-4 text-redaccent" />
          <h3 className="font-display font-bold text-white tracking-wide">
            Passcode-Protected Write Actions
          </h3>
          <span className="ml-auto font-mono text-[10px] uppercase tracking-widest text-zinc-500">
            {status?.writeEnabled ? 'Locked by IDA_WRITE_PASSCODE' : 'Disabled until passcode env set'}
          </span>
        </div>

        <form onSubmit={submitWrite} className="grid grid-cols-1 md:grid-cols-2 gap-3">
          <select
            value={writeAction}
            onChange={(e) => setWriteAction(e.target.value)}
            className="rounded border border-borderdim bg-obsidian px-3 py-2.5 font-mono text-xs text-white focus:outline-none focus:border-cyanaccent"
          >
            <option value="github_create_issue">GitHub: Create Issue</option>
            <option value="github_comment_issue">GitHub: Comment on Issue</option>
            <option value="jira_create_issue">JIRA: Create Issue</option>
            <option value="jira_add_comment">JIRA: Add Comment</option>
          </select>

          <input
            type="password"
            value={passcode}
            onChange={(e) => setPasscode(e.target.value)}
            placeholder="Write passcode (IDA_WRITE_PASSCODE)"
            className="rounded border border-borderdim bg-obsidian px-3 py-2.5 font-mono text-xs text-white placeholder:text-zinc-600 focus:outline-none focus:border-cyanaccent"
          />

          <input
            value={field1}
            onChange={(e) => setField1(e.target.value)}
            placeholder={
              writeAction === 'github_comment_issue'
                ? 'Issue number (e.g. 1)'
                : writeAction === 'jira_add_comment'
                ? 'JIRA issue key (e.g. KAN-1)'
                : 'Issue title / summary'
            }
            className="rounded border border-borderdim bg-obsidian px-3 py-2.5 font-mono text-xs text-white placeholder:text-zinc-600 focus:outline-none focus:border-cyanaccent"
          />

          <input
            value={field2}
            onChange={(e) => setField2(e.target.value)}
            placeholder="Description / comment body"
            className="rounded border border-borderdim bg-obsidian px-3 py-2.5 font-mono text-xs text-white placeholder:text-zinc-600 focus:outline-none focus:border-cyanaccent"
          />

          <button
            type="submit"
            disabled={writeBusy}
            className="md:col-span-2 inline-flex items-center justify-center gap-2 rounded border border-redaccent/60 bg-redaccent/15 hover:bg-redaccent/25 text-red-200 font-mono font-semibold text-xs uppercase tracking-wider px-4 py-2.5 transition"
          >
            {writeBusy ? <Loader2 className="w-4 h-4 animate-spin" /> : <Lock className="w-3.5 h-3.5" />}
            Execute Protected Action
          </button>
        </form>

        {writeMsg && (
          <p className={`font-mono text-xs ${writeMsg.ok ? 'text-emerald-400' : 'text-red-400'}`}>
            {writeMsg.text}
          </p>
        )}
      </section>
    </div>
  )
}
