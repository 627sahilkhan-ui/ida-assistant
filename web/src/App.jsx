import { useEffect, useState } from 'react'
import Navbar from './components/Navbar.jsx'
import AgentConsole from './components/AgentConsole.jsx'
import WorkflowDemo from './components/WorkflowDemo.jsx'
import IntegrationsPanel from './components/IntegrationsPanel.jsx'
import ToolsPanel from './components/ToolsPanel.jsx'
import DocsPanel from './components/DocsPanel.jsx'

export default function App() {
  const [activeTab, setActiveTab] = useState('agent')
  const [status, setStatus] = useState(null)

  useEffect(() => {
    fetch('/api/status')
      .then((r) => r.json())
      .then(setStatus)
      .catch(() => {})
  }, [])

  return (
    <div className="min-h-screen flex flex-col">
      <Navbar activeTab={activeTab} onSelectTab={setActiveTab} status={status} />

      <main className="flex-1 max-w-7xl w-full mx-auto px-4 sm:px-6 py-7">
        {activeTab === 'agent' && <AgentConsole />}
        {activeTab === 'workflow' && <WorkflowDemo />}
        {activeTab === 'integrations' && <IntegrationsPanel status={status} />}
        {activeTab === 'tools' && <ToolsPanel />}
        {activeTab === 'docs' && <DocsPanel />}
      </main>

      <footer className="border-t border-borderdim py-4 text-center font-mono text-[10px] tracking-widest text-zinc-600 uppercase">
        Intelligent Development Assistant · Built by Sahil Khan · MCP + Gemini + LangGraph
      </footer>
    </div>
  )
}
