import { Bot, BookOpen, GitBranch, Layers, Terminal, Wrench, ExternalLink } from 'lucide-react'

const TABS = [
  { id: 'agent', label: 'Agent Console', icon: Bot },
  { id: 'workflow', label: 'Workflow Demo', icon: GitBranch },
  { id: 'integrations', label: 'GitHub & JIRA', icon: Layers },
  { id: 'tools', label: 'MCP Tools', icon: Wrench },
  { id: 'docs', label: 'Docs', icon: BookOpen },
]

function StatusPill({ label, active }) {
  return (
    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded border border-borderdim bg-surface font-mono text-[10px] tracking-wider uppercase">
      <span className={`w-1.5 h-1.5 rounded-full ${active ? 'bg-cyanaccent shadow-[0_0_8px_#00d4ff]' : 'bg-zinc-600'}`} />
      <span className={active ? 'text-zinc-200' : 'text-zinc-500'}>{label}</span>
    </span>
  )
}

export default function Navbar({ activeTab, onSelectTab, status }) {
  return (
    <header className="sticky top-0 z-30 border-b border-borderdim bg-obsidian/90 backdrop-blur-md">
      <div className="max-w-7xl mx-auto px-4 sm:px-6">
        <div className="flex flex-wrap items-center justify-between gap-3 py-3.5">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded border border-cyanaccent/40 bg-cyanaccent/10 flex items-center justify-center">
              <Terminal className="w-4 h-4 text-cyanaccent" />
            </div>
            <div>
              <h1 className="font-display font-bold tracking-wider text-base sm:text-lg leading-none text-white">
                IDA <span className="text-cyanaccent">ASSISTANT</span>
              </h1>
              <p className="font-mono text-[10px] tracking-widest text-zinc-500 uppercase mt-1">
                MCP · Hybrid Agent · LangGraph Console
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <StatusPill label="GitHub" active={Boolean(status?.github?.configured)} />
            <StatusPill label="JIRA" active={Boolean(status?.jira?.configured)} />
            <StatusPill label={status?.gemini?.configured ? 'Gemini' : 'Heuristic'} active={Boolean(status?.gemini?.configured)} />
            <a
              href="https://github.com/627sahilkhan-ui/ida-assistant"
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded border border-borderdim hover:border-cyanaccent/50 font-mono text-[10px] tracking-wider uppercase text-zinc-300 hover:text-cyanaccent transition"
            >
              Repo <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </div>

        <nav className="flex items-center gap-1 overflow-x-auto pb-2 -mx-1 px-1">
          {TABS.map(({ id, label, icon: Icon }) => {
            const active = activeTab === id
            return (
              <button
                key={id}
                onClick={() => onSelectTab(id)}
                className={`flex items-center gap-2 px-3.5 py-2 rounded font-mono text-xs tracking-wide whitespace-nowrap transition border ${
                  active
                    ? 'bg-cyanaccent/10 text-cyanaccent border-cyanaccent/40'
                    : 'text-zinc-400 border-transparent hover:text-white hover:bg-white/5'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {label}
              </button>
            )
          })}
        </nav>
      </div>
    </header>
  )
}
